"""
Tests for WebSocketManager component.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, patch

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from trading.websocket_manager import (
    WebSocketManager,
    WebSocketError,
    WebSocketConnectionError,
    WebSocketTimeoutError,
)


class TestWebSocketManager:
    """Test WebSocketManager functionality"""

    @pytest.fixture
    def ws_manager(self):
        """Create WebSocketManager instance"""
        return WebSocketManager("wss://api.hyperliquid-testnet.xyz/ws")

    @pytest.fixture
    def mock_websocket(self):
        """Create mock websocket connection"""
        mock_ws = AsyncMock()
        mock_ws.state.name = "OPEN"
        mock_ws.closed = False
        mock_ws.ping.return_value = asyncio.Future()
        mock_ws.ping.return_value.set_result(None)
        return mock_ws

    def test_init(self, ws_manager):
        """Test WebSocketManager initialization"""
        assert ws_manager.ws_url == "wss://api.hyperliquid-testnet.xyz/ws"
        assert ws_manager.connection is None
        assert ws_manager.running is False
        assert ws_manager.subscriptions == {}
        assert ws_manager.event_handlers == {}

    @pytest.mark.asyncio
    async def test_connect_success(self, ws_manager, mock_websocket):
        """Test successful WebSocket connection"""

        async def mock_connect(*args, **kwargs):
            return mock_websocket

        with patch("websockets.connect", side_effect=mock_connect):
            with patch.object(ws_manager, "_test_dns_resolution") as mock_dns:
                mock_dns.return_value = None  # This is fine since it's patched
                await ws_manager.connect()

                assert ws_manager.connection == mock_websocket
                assert ws_manager.running is True
                assert ws_manager.reconnect_count == 0

    @pytest.mark.asyncio
    async def test_connect_timeout(self, ws_manager):
        """Test connection timeout"""
        with patch("websockets.connect", side_effect=asyncio.TimeoutError()):
            with pytest.raises(WebSocketTimeoutError):
                await ws_manager.connect()

    @pytest.mark.asyncio
    async def test_connect_connection_refused(self, ws_manager):
        """Test connection refused error"""
        with patch(
            "websockets.connect",
            side_effect=ConnectionRefusedError("Connection refused"),
        ):
            with pytest.raises(WebSocketConnectionError):
                await ws_manager.connect()

    @pytest.mark.asyncio
    async def test_disconnect(self, ws_manager, mock_websocket):
        """Test WebSocket disconnection"""
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        await ws_manager.disconnect()

        assert ws_manager.running is False
        assert ws_manager.connection is None
        mock_websocket.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_subscribe_to_fills(self, ws_manager, mock_websocket):
        """Test subscribing to user fills"""
        ws_manager.connection = mock_websocket
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        await ws_manager.subscribe_to_fills(user_address)

        mock_websocket.send.assert_called_once()
        assert f"userFills:{user_address}" in ws_manager.subscriptions

    @pytest.mark.asyncio
    async def test_subscribe_to_user_events(self, ws_manager, mock_websocket):
        """Test subscribing to user events"""
        ws_manager.connection = mock_websocket
        user_address = "0x123456789abcdef123456789abcdef123456789a"

        await ws_manager.subscribe_to_user_events(user_address)

        mock_websocket.send.assert_called_once()
        assert f"userEvents:{user_address}" in ws_manager.subscriptions

    @pytest.mark.asyncio
    async def test_subscribe_to_trades(self, ws_manager, mock_websocket):
        """Test subscribing to trades"""
        ws_manager.connection = mock_websocket
        coin = "BTC"

        await ws_manager.subscribe_to_trades(coin)

        mock_websocket.send.assert_called_once()
        assert f"trades:{coin}" in ws_manager.subscriptions

    @pytest.mark.asyncio
    async def test_subscribe_to_leader(self, ws_manager, mock_websocket):
        """Test subscribing to leader events"""
        ws_manager.connection = mock_websocket
        leader_address = "0x123456789abcdef123456789abcdef123456789a"

        await ws_manager.subscribe_to_leader(leader_address)

        # Should subscribe to both user events and fills
        assert mock_websocket.send.call_count == 2

    @pytest.mark.asyncio
    async def test_unsubscribe_from_leader(self, ws_manager, mock_websocket):
        """Test unsubscribing from leader"""
        ws_manager.connection = mock_websocket
        leader_address = "0x123456789abcdef123456789abcdef123456789a"

        # First subscribe
        await ws_manager.subscribe_to_leader(leader_address)

        # Reset mock to track unsubscribe calls
        mock_websocket.send.reset_mock()

        # Then unsubscribe
        await ws_manager.unsubscribe_from_leader(leader_address)

        # Should send unsubscribe messages
        assert mock_websocket.send.call_count >= 1

    @pytest.mark.asyncio
    async def test_register_event_handler(self, ws_manager):
        """Test registering event handlers"""

        def test_handler(event):
            pass

        ws_manager.register_event_handler("fill", test_handler)

        assert "fill" in ws_manager.event_handlers
        assert test_handler in ws_manager.event_handlers["fill"]

    @pytest.mark.asyncio
    async def test_start_monitoring_success(self, ws_manager, mock_websocket):
        """Test starting monitoring successfully"""
        with patch.object(ws_manager, "connect", return_value=None):
            result = await ws_manager.start_monitoring()
            assert result is True

    @pytest.mark.asyncio
    async def test_start_monitoring_fallback(self, ws_manager):
        """Test starting monitoring with fallback"""
        with patch.object(
            ws_manager, "connect", side_effect=WebSocketConnectionError("Failed")
        ):
            result = await ws_manager.start_monitoring(fallback_mode=True)
            assert result is False

    @pytest.mark.asyncio
    async def test_is_connected_true(self, ws_manager, mock_websocket):
        """Test is_connected when connected"""
        ws_manager.connection = mock_websocket

        result = await ws_manager.is_connected()
        assert result is True
        mock_websocket.ping.assert_called_once()

    @pytest.mark.asyncio
    async def test_is_connected_false(self, ws_manager):
        """Test is_connected when not connected"""
        result = await ws_manager.is_connected()
        assert result is False

    @pytest.mark.asyncio
    async def test_send_subscription_no_connection(self, ws_manager):
        """Test sending subscription without connection"""
        subscription = {"method": "subscribe", "id": 1}

        with pytest.raises(WebSocketError):
            await ws_manager._send_subscription(subscription)

    @pytest.mark.asyncio
    async def test_send_message_no_connection(self, ws_manager):
        """Test sending message without connection"""
        message = {"method": "test", "data": {}}

        with pytest.raises(WebSocketError):
            await ws_manager._send_message(message)

    @pytest.mark.asyncio
    async def test_handle_message_user_fills(self, ws_manager):
        """Test handling user fills message"""
        handler_called = False
        event_data = None

        def fill_handler(event):
            nonlocal handler_called, event_data
            handler_called = True
            event_data = event

        ws_manager.register_event_handler("fill", fill_handler)

        message = {
            "channel": "userFills",
            "data": {
                "user": "0x123456789abcdef",
                "fills": [{"coin": "BTC", "size": "1.0"}],
            },
        }

        await ws_manager._handle_message(message)

        assert handler_called
        assert event_data["type"] == "fill"

    @pytest.mark.asyncio
    async def test_handle_message_user_events(self, ws_manager):
        """Test handling user events message"""
        handler_called = False

        def event_handler(event):
            nonlocal handler_called
            handler_called = True

        ws_manager.register_event_handler("userEvent", event_handler)

        message = {
            "channel": "userEvents",
            "data": {"user": "0x123456789abcdef", "eventType": "userEvent"},
        }

        await ws_manager._handle_message(message)

        assert handler_called

    @pytest.mark.asyncio
    async def test_handle_message_trades(self, ws_manager):
        """Test handling trades message"""
        handler_called = False

        def trade_handler(event):
            nonlocal handler_called
            handler_called = True

        ws_manager.register_event_handler("trade", trade_handler)

        message = {
            "channel": "trades",
            "data": {"coin": "BTC", "price": "50000", "size": "1.0"},
        }

        await ws_manager._handle_message(message)

        assert handler_called

    @pytest.mark.asyncio
    async def test_handle_event_with_async_handler(self, ws_manager):
        """Test handling event with async handler"""
        handler_called = False

        async def async_handler(event):
            nonlocal handler_called
            handler_called = True

        ws_manager.register_event_handler("test", async_handler)

        event = {"type": "test", "data": {}}
        await ws_manager._handle_event(event)

        assert handler_called

    def test_get_subscription_status(self, ws_manager):
        """Test getting subscription status"""
        status = ws_manager.get_subscription_status()

        assert "connected" in status
        assert "running" in status
        assert "total_subscriptions" in status
        assert "active_subscriptions" in status
        assert "subscriptions" in status

    @pytest.mark.asyncio
    async def test_get_connection_info(self, ws_manager, mock_websocket):
        """Test getting connection info"""
        ws_manager.connection = mock_websocket

        info = await ws_manager.get_connection_info()

        assert "websocket_state" in info
        assert "connected" in info

    def test_get_next_subscription_id(self, ws_manager):
        """Test getting next subscription ID"""
        id1 = ws_manager._get_next_subscription_id()
        id2 = ws_manager._get_next_subscription_id()

        assert id2 == id1 + 1

    @pytest.mark.asyncio
    async def test_test_dns_resolution_success(self, ws_manager):
        """Test DNS resolution success"""
        with patch("socket.gethostbyname", return_value="1.2.3.4"):
            # Should not raise exception
            await ws_manager._test_dns_resolution()

    @pytest.mark.asyncio
    async def test_test_dns_resolution_failure(self, ws_manager):
        """Test DNS resolution failure"""
        with patch("socket.gethostbyname", side_effect=Exception("DNS failed")):
            with pytest.raises(Exception):
                await ws_manager._test_dns_resolution()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
