"""
Real WebSocket manager for Hyperliquid with leader monitoring.
"""

import asyncio
import json
import websockets
import socket
from typing import Dict, List, Any, Callable, Set
from datetime import datetime
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

logger = structlog.get_logger()


class WebSocketError(Exception):
    """WebSocket connection error"""

    pass


class WebSocketConnectionError(WebSocketError):
    """Connection-specific WebSocket error"""

    pass


class WebSocketTimeoutError(WebSocketError):
    """Timeout-specific WebSocket error"""

    pass


class WebSocketManager:
    """
    Real WebSocket manager for Hyperliquid API with leader account monitoring.
    """

    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self.connection = None
        self.subscriptions: Dict[str, Dict[str, Any]] = {}
        self.event_handlers: Dict[str, List[Callable]] = {}
        self.running = False
        self.reconnect_delay = 5
        self.max_reconnect_attempts = 10
        self.reconnect_count = 0
        self.last_heartbeat = None
        self.subscription_ids: Set[int] = set()
        self._subscription_counter = 0

    async def connect(self):
        """Establish WebSocket connection to Hyperliquid with enhanced error handling"""
        try:
            logger.info("Connecting to Hyperliquid WebSocket", url=self.ws_url)

            # First, test DNS resolution
            try:
                await self._test_dns_resolution()
            except Exception as dns_error:
                logger.warning("DNS resolution test failed", error=str(dns_error))
                # Continue anyway as DNS might be available during actual connection

            # Connect to WebSocket with timeout
            self.connection = await asyncio.wait_for(
                websockets.connect(
                    self.ws_url,
                    ping_interval=30,
                    ping_timeout=10,
                    close_timeout=10,
                    max_size=2**20,  # 1MB max message size
                ),
                timeout=45,  # Overall timeout including retries
            )

            self.running = True
            self.reconnect_count = 0
            self.last_heartbeat = datetime.utcnow()

            logger.info("WebSocket connected successfully")

            # Start message processing loop
            asyncio.create_task(self._message_loop())

            # Start heartbeat monitor
            asyncio.create_task(self._heartbeat_monitor())

            # Re-subscribe to existing subscriptions after reconnect
            if self.subscriptions:
                await self._resubscribe_all()

        except asyncio.TimeoutError:
            logger.error("WebSocket connection timeout")
            raise WebSocketTimeoutError(
                "Connection timeout - check network connectivity"
            )
        except socket.gaierror as e:
            logger.error("DNS resolution failed", error=str(e))
            raise WebSocketConnectionError(f"DNS resolution failed: {str(e)}")
        except ConnectionRefusedError as e:
            logger.error("Connection refused", error=str(e))
            raise WebSocketConnectionError(f"Connection refused: {str(e)}")
        except websockets.InvalidURI as e:
            logger.error("Invalid WebSocket URI", error=str(e))
            raise WebSocketConnectionError(f"Invalid URI: {str(e)}")
        except Exception as e:
            logger.error(
                "WebSocket connection failed", error=str(e), error_type=type(e).__name__
            )
            if "Temporary failure in name resolution" in str(e):
                raise WebSocketConnectionError(f"DNS resolution failed: {str(e)}")
            elif "timeout" in str(e).lower():
                raise WebSocketTimeoutError(f"Connection timeout: {str(e)}")
            else:
                raise WebSocketError(f"Connection failed: {str(e)}")

    async def _test_dns_resolution(self):
        """Test DNS resolution for the WebSocket URL"""
        try:
            # Extract hostname from WebSocket URL
            hostname = (
                self.ws_url.replace("wss://", "")
                .replace("ws://", "")
                .split("/")[0]
                .split(":")[0]
            )

            # Test DNS resolution with timeout
            loop = asyncio.get_event_loop()
            await asyncio.wait_for(
                loop.run_in_executor(None, socket.gethostbyname, hostname), timeout=10
            )
            logger.debug("DNS resolution successful", hostname=hostname)

        except asyncio.TimeoutError:
            raise Exception(f"DNS resolution timeout for {hostname}")
        except socket.gaierror as e:
            raise Exception(f"DNS resolution failed for {hostname}: {str(e)}")
        except Exception as e:
            raise Exception(f"DNS test failed: {str(e)}")

    async def disconnect(self):
        """Close WebSocket connection"""
        self.running = False

        if self.connection:
            try:
                await self.connection.close()
            except Exception as e:
                logger.warning("Error closing WebSocket connection", error=str(e))

            self.connection = None

        logger.info("WebSocket disconnected")

    async def subscribe_to_fills(self, user_address: str):
        """Subscribe to user fills"""
        subscription_id = self._get_next_subscription_id()

        subscription = {
            "method": "subscribe",
            "subscription": {"type": "userFills", "user": user_address},
            "id": subscription_id,
        }

        await self._send_subscription(subscription)

        self.subscriptions[f"userFills:{user_address}"] = {
            "subscription_id": subscription_id,
            "user_address": user_address,
            "type": "userFills",
            "subscribed_at": datetime.utcnow().isoformat(),
            "active": True,
        }

        logger.info("Subscribed to user fills", address=user_address[:8] + "...")

    async def subscribe_to_user_events(self, user_address: str):
        """Subscribe to all user events (fills, funding, liquidations)"""
        subscription_id = self._get_next_subscription_id()

        subscription = {
            "method": "subscribe",
            "subscription": {"type": "userEvents", "user": user_address},
            "id": subscription_id,
        }

        await self._send_subscription(subscription)

        self.subscriptions[f"userEvents:{user_address}"] = {
            "subscription_id": subscription_id,
            "user_address": user_address,
            "type": "userEvents",
            "subscribed_at": datetime.utcnow().isoformat(),
            "active": True,
        }

        logger.info("Subscribed to user events", address=user_address[:8] + "...")

    async def subscribe_to_trades(self, coin: str):
        """Subscribe to trades for a specific coin"""
        subscription_id = self._get_next_subscription_id()

        subscription = {
            "method": "subscribe",
            "subscription": {"type": "trades", "coin": coin},
            "id": subscription_id,
        }

        await self._send_subscription(subscription)

        self.subscriptions[f"trades:{coin}"] = {
            "subscription_id": subscription_id,
            "coin": coin,
            "type": "trades",
            "subscribed_at": datetime.utcnow().isoformat(),
            "active": True,
        }

        logger.info("Subscribed to trades", coin=coin)

    async def subscribe_to_leader(self, leader_address: str):
        """Subscribe to leader account events (fills and user events)"""
        await self.subscribe_to_user_events(leader_address)
        await self.subscribe_to_fills(leader_address)

        logger.info("Subscribed to leader", address=leader_address[:8] + "...")

    async def unsubscribe_from_leader(self, leader_address: str):
        """Unsubscribe from leader account events"""
        # Find and unsubscribe from related subscriptions
        keys_to_remove = []

        for key, subscription in self.subscriptions.items():
            if subscription.get("user_address") == leader_address:
                try:
                    unsubscribe_msg = {
                        "method": "unsubscribe",
                        "subscription": subscription["subscription_id"],
                    }
                    await self._send_message(unsubscribe_msg)
                    keys_to_remove.append(key)

                except Exception as e:
                    logger.error("Failed to unsubscribe", key=key, error=str(e))

        # Remove from local subscriptions
        for key in keys_to_remove:
            del self.subscriptions[key]

        logger.info("Unsubscribed from leader", address=leader_address[:8] + "...")

    def register_event_handler(self, event_type: str, handler: Callable):
        """Register event handler for specific event types"""
        if event_type not in self.event_handlers:
            self.event_handlers[event_type] = []

        self.event_handlers[event_type].append(handler)
        logger.info("Registered event handler", event_type=event_type)

    async def start_monitoring(self, fallback_mode: bool = True):
        """Start monitoring with real WebSocket connection and optional fallback"""
        try:
            if not self.connection:
                await self.connect()

            logger.info("Starting real WebSocket monitoring")
            return True

        except (WebSocketConnectionError, WebSocketTimeoutError) as e:
            logger.error("Failed to start WebSocket monitoring", error=str(e))

            if fallback_mode:
                logger.info(
                    "WebSocket failed - running in fallback mode without real-time monitoring"
                )
                # In fallback mode, we don't have real-time monitoring but the bot can still function
                # by polling APIs periodically instead of WebSocket events
                return False
            else:
                raise

    async def is_connected(self) -> bool:
        """Check if WebSocket is currently connected and healthy"""
        if not self.connection:
            return False

        try:
            # Try to ping the connection
            if (
                hasattr(self.connection, "state")
                and self.connection.state.name == "OPEN"
            ):
                await asyncio.wait_for(self.connection.ping(), timeout=5)
                return True
        except Exception as e:
            logger.debug("Connection health check failed", error=str(e))
            return False

        return False

    async def _send_subscription(self, subscription: Dict[str, Any]):
        """Send subscription message to WebSocket"""
        if not self.connection:
            raise WebSocketError("WebSocket not connected")

        try:
            message = json.dumps(subscription)
            await self.connection.send(message)
            logger.debug("Subscription sent", subscription_id=subscription.get("id"))

        except Exception as e:
            logger.error("Failed to send subscription", error=str(e))
            raise WebSocketError(f"Failed to send subscription: {str(e)}")

    async def _send_message(self, message: Dict[str, Any]):
        """Send message to WebSocket"""
        if not self.connection:
            raise WebSocketError("WebSocket not connected")

        try:
            msg_json = json.dumps(message)
            await self.connection.send(msg_json)
            logger.debug("Message sent", message_type=message.get("method"))

        except Exception as e:
            logger.error("Failed to send message", error=str(e))
            raise WebSocketError(f"Failed to send message: {str(e)}")

    async def _message_loop(self):
        """Main message processing loop"""
        while self.running and self.connection:
            try:
                # Wait for message with timeout
                message = await asyncio.wait_for(
                    self.connection.recv(),
                    timeout=60,  # 60 second timeout
                )

                self.last_heartbeat = datetime.utcnow()

                # Parse and handle message
                try:
                    data = json.loads(message)
                    await self._handle_message(data)

                except json.JSONDecodeError as e:
                    logger.warning(
                        "Failed to parse WebSocket message",
                        error=str(e),
                        message=message[:100],
                    )

            except asyncio.TimeoutError:
                logger.warning("WebSocket message timeout")
                # Check if connection is still alive
                if self.connection:
                    try:
                        await self.connection.ping()
                    except Exception:
                        logger.error("WebSocket connection lost")
                        break

            except websockets.ConnectionClosed:
                logger.warning("WebSocket connection closed")
                break

            except Exception as e:
                logger.error("Error in message loop", error=str(e))
                break

        # Connection lost, attempt reconnect
        if self.running:
            logger.info("Attempting to reconnect WebSocket")
            await self._reconnect()

    async def _handle_message(self, data: Dict[str, Any]):
        """Handle incoming WebSocket message"""
        try:
            # Check message type
            if "channel" in data:
                # This is a channel message (user events, fills, etc.)
                channel = data["channel"]
                message_data = data["data"]

                # Determine event type based on channel
                if channel == "userFills":
                    await self._handle_event({"type": "fill", "data": message_data})

                elif channel == "userEvents":
                    # User events can be fills, funding, liquidations
                    event_type = message_data.get("eventType", "userEvent")
                    await self._handle_event({"type": event_type, "data": message_data})

                elif channel == "trades":
                    await self._handle_event({"type": "trade", "data": message_data})

                else:
                    logger.debug("Unknown channel message", channel=channel)

            elif "method" in data:
                # This is a response to our subscription request
                method = data["method"]
                if method == "subscriptionResponse":
                    logger.debug("Subscription confirmed", data=data)

            else:
                logger.debug("Unknown message format", data=data)

        except Exception as e:
            logger.error("Error handling message", error=str(e), data=data)

    async def _handle_event(self, event: Dict[str, Any]):
        """Handle parsed event and call registered handlers"""
        event_type = event.get("type")

        # Add timestamp if not present
        if "timestamp" not in event:
            event["timestamp"] = datetime.utcnow().isoformat()

        logger.debug("Handling event", event_type=event_type)

        # Call registered handlers
        if event_type in self.event_handlers:
            for handler in self.event_handlers[event_type]:
                try:
                    if asyncio.iscoroutinefunction(handler):
                        await handler(event)
                    else:
                        handler(event)
                except Exception as e:
                    logger.error(
                        "Error in event handler", event_type=event_type, error=str(e)
                    )

    async def _heartbeat_monitor(self):
        """Monitor WebSocket connection health"""
        while self.running and self.connection:
            try:
                await asyncio.sleep(30)  # Check every 30 seconds

                if self.last_heartbeat:
                    time_since_heartbeat = (
                        datetime.utcnow() - self.last_heartbeat
                    ).total_seconds()

                    if time_since_heartbeat > 90:  # No message for 90 seconds
                        logger.warning(
                            "WebSocket heartbeat timeout", seconds=time_since_heartbeat
                        )
                        break

            except Exception as e:
                logger.error("Error in heartbeat monitor", error=str(e))
                break

    @retry(
        stop=stop_after_attempt(10),
        wait=wait_exponential(multiplier=1, min=4, max=300),
        reraise=True,
    )
    async def _reconnect(self):
        """Reconnect with exponential backoff"""
        if not self.running:
            return

        self.reconnect_count += 1
        logger.info("Attempting WebSocket reconnect", attempt=self.reconnect_count)

        try:
            # Close existing connection
            if self.connection:
                await self.connection.close()
                self.connection = None

            # Wait before reconnecting
            await asyncio.sleep(
                min(self.reconnect_delay * (2**self.reconnect_count), 60)
            )

            # Attempt reconnection
            await self.connect()

            logger.info("WebSocket reconnected successfully")

        except Exception as e:
            logger.error("Reconnect failed", attempt=self.reconnect_count, error=str(e))
            raise

    async def _resubscribe_all(self):
        """Re-subscribe to all active subscriptions after reconnect"""
        for key, subscription in self.subscriptions.items():
            if subscription["active"]:
                try:
                    subscription_type = subscription["type"]

                    if subscription_type == "userFills":
                        await self.subscribe_to_fills(subscription["user_address"])
                    elif subscription_type == "userEvents":
                        await self.subscribe_to_user_events(
                            subscription["user_address"]
                        )
                    elif subscription_type == "trades":
                        await self.subscribe_to_trades(subscription["coin"])

                    logger.debug("Re-subscribed", key=key)

                except Exception as e:
                    logger.error("Failed to re-subscribe", key=key, error=str(e))

    def _get_next_subscription_id(self) -> int:
        """Get next subscription ID"""
        self._subscription_counter += 1
        return self._subscription_counter

    def get_subscription_status(self) -> Dict[str, Any]:
        """Get current subscription status"""
        active_subscriptions = [
            {
                "key": key,
                "type": sub["type"],
                "address": sub.get("user_address", sub.get("coin", "unknown"))[:8]
                + "...",
                "subscribed_at": sub["subscribed_at"],
                "active": sub["active"],
            }
            for key, sub in self.subscriptions.items()
        ]

        return {
            "connected": self.connection is not None
            and hasattr(self.connection, "closed")
            and not self.connection.closed,
            "running": self.running,
            "total_subscriptions": len(self.subscriptions),
            "active_subscriptions": len(
                [s for s in self.subscriptions.values() if s["active"]]
            ),
            "reconnect_count": self.reconnect_count,
            "last_heartbeat": (
                self.last_heartbeat.isoformat() if self.last_heartbeat else None
            ),
            "subscriptions": active_subscriptions,
        }

    async def get_connection_info(self) -> Dict[str, Any]:
        """Get detailed connection information"""
        info = self.get_subscription_status()

        if self.connection:
            info.update(
                {
                    "websocket_state": str(self.connection.state),
                    "local_address": (
                        str(self.connection.local_address)
                        if hasattr(self.connection, "local_address")
                        else None
                    ),
                    "remote_address": (
                        str(self.connection.remote_address)
                        if hasattr(self.connection, "remote_address")
                        else None
                    ),
                }
            )

        return info
