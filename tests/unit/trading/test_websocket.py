"""
Unit tests for WebSocketManager
"""

import pytest
import json
from unittest.mock import AsyncMock, patch

from src.trading.websocket_manager import WebSocketManager


class TestWebSocketManager:
    """Test the WebSocketManager class"""

    @pytest.fixture
    def ws_manager(self):
        """Create a WebSocketManager instance for testing"""
        return WebSocketManager("wss://test-websocket.example.com")

    @pytest.fixture
    def mock_websocket(self):
        """Create a mock websocket connection"""
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()
        mock_ws.recv = AsyncMock()
        mock_ws.close = AsyncMock()
        return mock_ws

    def test_init(self, ws_manager):
        """Test WebSocketManager initialization"""
        assert ws_manager.ws_url == "wss://test-websocket.example.com"
        assert ws_manager.connection is None
        assert ws_manager.running is False
        assert len(ws_manager.subscriptions) == 0
        assert len(ws_manager.event_handlers) == 0

    @pytest.mark.asyncio
    async def test_connect_success(self, ws_manager, mock_websocket):
        """Test successful WebSocket connection"""
        with patch("websockets.connect") as mock_connect:
            mock_connect.return_value.__aenter__.return_value = mock_websocket

            await ws_manager.connect()

            assert ws_manager.connection == mock_websocket
            assert ws_manager.running is True
            mock_connect.assert_called_once_with(ws_manager.ws_url)

    @pytest.mark.asyncio
    async def test_connect_failure(self, ws_manager):
        """Test WebSocket connection failure"""
        with patch("websockets.connect") as mock_connect:
            mock_connect.side_effect = Exception("Connection failed")

            with pytest.raises(Exception):
                await ws_manager.connect()

            assert ws_manager.connection is None
            assert ws_manager.running is False

    @pytest.mark.asyncio
    async def test_disconnect(self, ws_manager, mock_websocket):
        """Test WebSocket disconnection"""
        # Setup connected state
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        await ws_manager.disconnect()

        assert ws_manager.running is False
        mock_websocket.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnect_when_not_connected(self, ws_manager):
        """Test disconnection when not connected"""
        # Should not raise exception
        await ws_manager.disconnect()
        assert ws_manager.running is False

    def test_register_event_handler(self, ws_manager):
        """Test registering event handlers"""

        async def dummy_handler(event):
            pass

        ws_manager.register_event_handler("fill", dummy_handler)

        assert "fill" in ws_manager.event_handlers
        assert dummy_handler in ws_manager.event_handlers["fill"]

    def test_register_multiple_handlers_same_event(self, ws_manager):
        """Test registering multiple handlers for same event type"""

        async def handler1(event):
            pass

        async def handler2(event):
            pass

        ws_manager.register_event_handler("fill", handler1)
        # Second handler should be added to the list
        ws_manager.register_event_handler("fill", handler2)

        assert handler1 in ws_manager.event_handlers["fill"]
        assert handler2 in ws_manager.event_handlers["fill"]
        assert len(ws_manager.event_handlers["fill"]) == 2

    @pytest.mark.asyncio
    async def test_subscribe_to_leader(self, ws_manager, mock_websocket):
        """Test subscribing to leader events"""
        leader_address = "0x1234567890abcdef"
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        await ws_manager.subscribe_to_leader(leader_address)

        # Check that both user events and fills subscriptions were created
        assert f"userEvents:{leader_address}" in ws_manager.subscriptions
        assert f"userFills:{leader_address}" in ws_manager.subscriptions
        assert (
            mock_websocket.send.call_count == 2
        )  # Two subscriptions: userEvents and userFills

        # Verify the subscription message format for the first call (userEvents)
        first_call_args = mock_websocket.send.call_args_list[0][0][0]
        message = json.loads(first_call_args)
        assert message["method"] == "subscribe"
        assert message["subscription"]["type"] == "userEvents"
        assert message["subscription"]["user"] == leader_address

    @pytest.mark.asyncio
    async def test_subscribe_when_not_connected(self, ws_manager):
        """Test subscribing when not connected"""
        leader_address = "0x1234567890abcdef"

        with pytest.raises(Exception, match="WebSocket not connected"):
            await ws_manager.subscribe_to_leader(leader_address)

    @pytest.mark.asyncio
    async def test_subscribe_duplicate_leader(self, ws_manager, mock_websocket):
        """Test subscribing to same leader twice"""
        leader_address = "0x1234567890abcdef"
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        # Subscribe first time
        await ws_manager.subscribe_to_leader(leader_address)
        assert mock_websocket.send.call_count == 2  # userEvents + userFills

        # Subscribe second time - will send again (no duplicate prevention)
        await ws_manager.subscribe_to_leader(leader_address)
        assert mock_websocket.send.call_count == 4  # 2 more calls

    @pytest.mark.asyncio
    async def test_unsubscribe_from_leader(self, ws_manager, mock_websocket):
        """Test unsubscribing from leader events"""
        leader_address = "0x1234567890abcdef"
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        # Set up existing subscriptions
        ws_manager.subscriptions[f"userEvents:{leader_address}"] = {
            "subscription_id": 1,
            "user_address": leader_address,
            "type": "userEvents",
        }
        ws_manager.subscriptions[f"userFills:{leader_address}"] = {
            "subscription_id": 2,
            "user_address": leader_address,
            "type": "userFills",
        }

        await ws_manager.unsubscribe_from_leader(leader_address)

        assert f"userEvents:{leader_address}" not in ws_manager.subscriptions
        assert f"userFills:{leader_address}" not in ws_manager.subscriptions
        assert mock_websocket.send.call_count == 2  # Two unsubscribe calls

        # Verify the unsubscription message format for first call
        first_call_args = mock_websocket.send.call_args_list[0][0][0]
        message = json.loads(first_call_args)
        assert message["method"] == "unsubscribe"

    @pytest.mark.asyncio
    async def test_unsubscribe_when_not_subscribed(self, ws_manager, mock_websocket):
        """Test unsubscribing from leader not subscribed to"""
        leader_address = "0x1234567890abcdef"
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        # Should not raise exception
        await ws_manager.unsubscribe_from_leader(leader_address)
        # Should not send unsubscribe message
        mock_websocket.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_with_handler(self, ws_manager):
        """Test handling message with registered handler"""
        handler_called = False
        received_event = None

        async def test_handler(event):
            nonlocal handler_called, received_event
            handler_called = True
            received_event = event

        ws_manager.register_event_handler("fill", test_handler)

        message = {
            "channel": "userEvents",
            "data": {"fills": [{"coin": "BTC", "sz": "0.1", "px": "50000"}]},
        }

        await ws_manager._handle_message(message)

        assert handler_called
        assert received_event == message

    @pytest.mark.asyncio
    async def test_handle_message_without_handler(self, ws_manager):
        """Test handling message without registered handler"""
        message = {"channel": "unknownEvent", "data": {"test": "data"}}

        # Should not raise exception
        await ws_manager._handle_message(message)

    @pytest.mark.asyncio
    async def test_handle_message_handler_exception(self, ws_manager):
        """Test handling message when handler raises exception"""

        async def failing_handler(event):
            raise Exception("Handler failed")

        ws_manager.register_event_handler("fill", failing_handler)

        message = {"channel": "userEvents", "data": {"fills": []}}

        # Should not raise exception, but log error
        await ws_manager._handle_message(message)

    @pytest.mark.asyncio
    async def test_start_monitoring(self, ws_manager, mock_websocket):
        """Test starting message monitoring"""
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        # Mock received messages
        messages = [
            '{"channel": "userEvents", "data": {"fills": []}}',
            '{"channel": "notification", "data": {"msg": "test"}}',
        ]
        mock_websocket.recv.side_effect = messages + [Exception("Connection closed")]

        handler_calls = []

        async def test_handler(event):
            handler_calls.append(event)

        ws_manager.register_event_handler("userEvents", test_handler)

        # Start monitoring (should handle messages until exception)
        try:
            await ws_manager.start_monitoring()
        except Exception:
            pass

        # Verify messages were processed
        assert len(handler_calls) == 1
        assert handler_calls[0]["channel"] == "userEvents"

    @pytest.mark.asyncio
    async def test_start_monitoring_not_connected(self, ws_manager):
        """Test starting monitoring when not connected"""
        with pytest.raises(RuntimeError, match="WebSocket not connected"):
            await ws_manager.start_monitoring()

    @pytest.mark.asyncio
    async def test_reconnect_logic(self, ws_manager, mock_websocket):
        """Test automatic reconnection logic"""
        with patch.object(ws_manager, "connect") as mock_connect:
            with patch.object(ws_manager, "subscribe_to_leader") as mock_subscribe:
                # Setup initial state
                ws_manager.subscriptions = {"0x1234567890abcdef", "0xabcdef1234567890"}

                await ws_manager._reconnect()

                # Verify reconnection and re-subscription
                mock_connect.assert_called_once()
                assert mock_subscribe.call_count == len(ws_manager.subscriptions)

    @pytest.mark.asyncio
    async def test_get_subscription_status(self, ws_manager, mock_websocket):
        """Test getting subscription status"""
        # Not connected
        status = ws_manager.get_subscription_status()
        assert status["connected"] is False
        assert status["running"] is False
        assert status["subscriptions"] == 0

        # Connected with subscriptions
        ws_manager.connection = mock_websocket
        ws_manager.running = True
        ws_manager.subscriptions = {"0x1234567890abcdef", "0xabcdef1234567890"}

        status = ws_manager.get_subscription_status()
        assert status["connected"] is True
        assert status["running"] is True
        assert status["subscriptions"] == 2

    @pytest.mark.asyncio
    async def test_message_parsing_invalid_json(self, ws_manager):
        """Test handling invalid JSON messages"""
        # Should not raise exception
        await ws_manager._handle_message("invalid json")

    @pytest.mark.asyncio
    async def test_connection_cleanup_on_error(self, ws_manager, mock_websocket):
        """Test connection cleanup when error occurs"""
        ws_manager.connection = mock_websocket
        ws_manager.running = True

        # Simulate connection error during send
        mock_websocket.send.side_effect = Exception("Connection lost")

        try:
            await ws_manager.subscribe_to_leader("0x1234567890abcdef")
        except Exception:
            pass

        # Connection should be cleaned up
        assert ws_manager.connection is None
        assert ws_manager.running is False
