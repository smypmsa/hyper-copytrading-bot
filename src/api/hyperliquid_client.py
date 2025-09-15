"""
Real Hyperliquid API client using official Python SDK.
"""
import asyncio
import json
import re
from typing import Dict, List, Any, Optional
from decimal import Decimal
import structlog
from hyperliquid.info import Info
from hyperliquid.exchange import Exchange
from hyperliquid.utils import constants
from eth_account import Account
import aiohttp

# Import rate limiter components
try:
    from ..trading.advanced_rate_limiter import (
        AdvancedRateLimiter, RateLimitConfig, BackoffStrategy, CircuitBreakerConfig
    )
except ImportError:
    # Fallback for direct execution
    import sys
    import os
    sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'trading'))
    from advanced_rate_limiter import (
        AdvancedRateLimiter, RateLimitConfig, BackoffStrategy, CircuitBreakerConfig
    )

logger = structlog.get_logger()


class TradingError(Exception):
    """Base trading error with correlation ID"""
    def __init__(self, message: str, correlation_id: str = None):
        import uuid
        self.correlation_id = correlation_id or str(uuid.uuid4())
        super().__init__(f"{message} [ID: {self.correlation_id}]")


class ValidationError(TradingError):
    """Validation error for invalid inputs"""
    pass


class HyperliquidClient:
    """
    Real Hyperliquid API client using official Python SDK.
    """

    def __init__(self, api_key: str = None, private_key: str = None, testnet: bool = True,
                 enable_rate_limiting: bool = True):
        self.api_key = api_key
        self.private_key = private_key
        self.testnet = testnet

        # Set up URLs based on testnet flag
        if testnet:
            self.base_url = constants.TESTNET_API_URL
            self.ws_url = "wss://api.hyperliquid-testnet.xyz/ws"
        else:
            self.base_url = constants.MAINNET_API_URL
            self.ws_url = "wss://api.hyperliquid.xyz/ws"

        # Initialize rate limiter
        if enable_rate_limiting:
            self.rate_limiter = AdvancedRateLimiter(
                rate_config=RateLimitConfig(
                    requests_per_second=8.0,  # Conservative rate limit
                    burst_size=15,
                    window_size=60.0
                ),
                backoff_strategy=BackoffStrategy(
                    initial_delay=1.0,
                    max_delay=30.0,
                    multiplier=2.0,
                    jitter=True,
                    max_retries=3
                ),
                circuit_config=CircuitBreakerConfig(
                    failure_threshold=5,
                    success_threshold=3,
                    timeout=60.0
                )
            )
        else:
            self.rate_limiter = None

        # Initialize SDK components
        self.info = Info(base_url=self.base_url, skip_ws=True)

        # Only initialize exchange if we have private key
        self.exchange = None
        self.wallet = None
        if private_key:
            try:
                # Create wallet from private key
                self.wallet = Account.from_key(private_key)

                # Initialize exchange with wallet
                self.exchange = Exchange(
                    wallet=self.wallet,
                    base_url=self.base_url
                )
                logger.info("Exchange client initialized", testnet=testnet, address=self.wallet.address)
            except Exception as e:
                logger.error("Failed to initialize exchange client", error=str(e))
                self.exchange = None
                self.wallet = None

    def _validate_ethereum_address(self, address: str) -> bool:
        """Validate Ethereum address format"""
        if not address:
            return False

        # Remove 0x prefix if present
        if address.startswith("0x"):
            address = address[2:]

        # Check if it's a valid hex string of 40 characters
        if len(address) != 40:
            return False

        try:
            int(address, 16)
            return True
        except ValueError:
            return False

    async def get_user_state(self, user_address: str) -> Dict[str, Any]:
        """Get user account state from Hyperliquid"""
        # Validate address format first
        if not self._validate_ethereum_address(user_address):
            logger.error("Invalid address format", address=user_address)
            raise ValidationError(f"Invalid Ethereum address format: {user_address}")

        async def _api_call():
            # Use the info client to get user state
            return self.info.user_state(user_address)

        try:
            # Execute with rate limiting if enabled
            if self.rate_limiter:
                user_state = await self.rate_limiter.execute(_api_call)
            else:
                user_state = _api_call()

            if not user_state:
                logger.warning("No user state returned", address=user_address)
                return {
                    "assetPositions": [],
                    "crossMarginSummary": {
                        "accountValue": "0.0",
                        "totalMarginUsed": "0.0",
                        "totalNtlPos": "0.0",
                        "totalRawUsd": "0.0"
                    },
                    "withdrawable": "0.0"
                }

            logger.info("User state retrieved", address=user_address[:8] + "...")
            return user_state

        except ValidationError:
            # Re-raise validation errors
            raise
        except json.JSONDecodeError as e:
            logger.error("JSON parsing error", address=user_address, error=str(e))
            raise TradingError(f"Invalid response format from API: {str(e)}")
        except Exception as e:
            logger.error("Failed to get user state", address=user_address, error=str(e))
            # Check if it's a known API error format
            if "Failed to deserialize" in str(e) or "JSON" in str(e):
                raise TradingError(f"Invalid response format - address may not exist: {str(e)}")
            raise TradingError(f"Failed to get user state: {str(e)}")

    async def get_open_orders(self, user_address: str) -> List[Dict[str, Any]]:
        """Get open orders for user"""
        # Validate address format first
        if not self._validate_ethereum_address(user_address):
            logger.error("Invalid address format", address=user_address)
            raise ValidationError(f"Invalid Ethereum address format: {user_address}")

        async def _api_call():
            return self.info.open_orders(user_address)

        try:
            # Execute with rate limiting if enabled
            if self.rate_limiter:
                open_orders = await self.rate_limiter.execute(_api_call)
            else:
                open_orders = _api_call()

            logger.info("Open orders retrieved", address=user_address[:8] + "...", count=len(open_orders or []))
            return open_orders or []

        except ValidationError:
            raise
        except json.JSONDecodeError as e:
            logger.error("JSON parsing error", address=user_address, error=str(e))
            raise TradingError(f"Invalid response format from API: {str(e)}")
        except Exception as e:
            logger.error("Failed to get open orders", address=user_address, error=str(e))
            if "Failed to deserialize" in str(e) or "JSON" in str(e):
                raise TradingError(f"Invalid response format - address may not exist: {str(e)}")
            raise TradingError(f"Failed to get open orders: {str(e)}")

    async def place_order(self, order_request: Dict[str, Any]) -> Dict[str, Any]:
        """Place order using exchange client"""
        if not self.exchange:
            raise TradingError("Exchange client not initialized - API keys required")

        async def _api_call():
            # Convert our order format to Hyperliquid format
            hl_order = self._convert_order_format(order_request)
            logger.info("Placing order", order=hl_order)
            # Place the order
            return self.exchange.order(hl_order)

        try:
            # Execute with rate limiting if enabled (higher weight for trading)
            if self.rate_limiter:
                result = await self.rate_limiter.execute(_api_call, weight=3)
            else:
                result = _api_call()

            if result and result.get("status") == "ok":
                logger.info("Order placed successfully", result=result)
                return result
            else:
                error_msg = result.get("response", "Unknown error") if result else "No response"
                logger.error("Order placement failed", error=error_msg)
                raise TradingError(f"Order failed: {error_msg}")

        except Exception as e:
            logger.error("Order placement error", error=str(e), order=order_request)
            raise TradingError(f"Order placement failed: {str(e)}")

    async def cancel_order(self, oid: int, coin: str) -> Dict[str, Any]:
        """Cancel order by ID"""
        if not self.exchange:
            raise TradingError("Exchange client not initialized - API keys required")

        async def _api_call():
            cancel_request = {
                "a": coin,
                "o": oid
            }
            return self.exchange.cancel(cancel_request)

        try:
            # Execute with rate limiting if enabled (higher weight for trading)
            if self.rate_limiter:
                result = await self.rate_limiter.execute(_api_call, weight=2)
            else:
                result = _api_call()

            if result and result.get("status") == "ok":
                logger.info("Order cancelled", oid=oid, coin=coin)
                return result
            else:
                error_msg = result.get("response", "Unknown error") if result else "No response"
                raise TradingError(f"Cancel failed: {error_msg}")

        except Exception as e:
            logger.error("Order cancellation error", oid=oid, error=str(e))
            raise TradingError(f"Cancel failed: {str(e)}")

    async def get_market_data(self, coin: str) -> Dict[str, Any]:
        """Get market data for a coin"""
        try:
            # Get all market data and filter for our coin
            all_mids = self.info.all_mids()

            if coin in all_mids:
                mid_price = all_mids[coin]

                # Get additional market info if available
                meta = self.info.meta()
                universe = meta.get("universe", [])

                coin_info = None
                for asset in universe:
                    if asset.get("name") == coin:
                        coin_info = asset
                        break

                return {
                    "coin": coin,
                    "markPx": str(mid_price),
                    "midPx": str(mid_price),
                    "prevDayPx": str(float(mid_price) * 0.98),  # Approximate
                    "dayNtlVlm": coin_info.get("dayNtlVlm", "0") if coin_info else "0"
                }
            else:
                logger.warning("Coin not found in market data", coin=coin)
                return {
                    "coin": coin,
                    "markPx": "0",
                    "midPx": "0",
                    "prevDayPx": "0",
                    "dayNtlVlm": "0"
                }

        except Exception as e:
            logger.error("Failed to get market data", coin=coin, error=str(e))
            raise TradingError(f"Failed to get market data: {str(e)}")

    async def get_fills(self, user_address: str) -> List[Dict[str, Any]]:
        """Get recent fills for user"""
        # Validate address format first
        if not self._validate_ethereum_address(user_address):
            logger.error("Invalid address format", address=user_address)
            raise ValidationError(f"Invalid Ethereum address format: {user_address}")

        try:
            fills = self.info.user_fills(user_address)
            logger.info("Fills retrieved", address=user_address[:8] + "...", count=len(fills))
            return fills or []

        except ValidationError:
            raise
        except json.JSONDecodeError as e:
            logger.error("JSON parsing error", address=user_address, error=str(e))
            raise TradingError(f"Invalid response format from API: {str(e)}")
        except Exception as e:
            logger.error("Failed to get fills", address=user_address, error=str(e))
            if "Failed to deserialize" in str(e) or "JSON" in str(e):
                raise TradingError(f"Invalid response format - address may not exist: {str(e)}")
            raise TradingError(f"Failed to get fills: {str(e)}")

    async def get_funding_history(self, user_address: str, start_time: int, end_time: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get funding history for user"""
        # Validate address format first
        if not self._validate_ethereum_address(user_address):
            logger.error("Invalid address format", address=user_address)
            raise ValidationError(f"Invalid Ethereum address format: {user_address}")

        try:
            funding_history = self.info.funding_history(user_address, start_time, end_time)
            return funding_history or []

        except ValidationError:
            raise
        except json.JSONDecodeError as e:
            logger.error("JSON parsing error", address=user_address, error=str(e))
            raise TradingError(f"Invalid response format from API: {str(e)}")
        except Exception as e:
            logger.error("Failed to get funding history", address=user_address, error=str(e))
            if "Failed to deserialize" in str(e) or "JSON" in str(e):
                raise TradingError(f"Invalid response format - address may not exist: {str(e)}")
            raise TradingError(f"Failed to get funding history: {str(e)}")

    def _convert_order_format(self, order_request: Dict[str, Any]) -> Dict[str, Any]:
        """Convert our order format to Hyperliquid SDK format"""

        # Extract order details
        coin = order_request["coin"]
        is_buy = order_request["is_buy"]
        size = order_request["sz"]
        limit_px = order_request.get("limit_px")
        order_type = order_request.get("order_type", {"limit": {"tif": "Gtc"}})
        reduce_only = order_request.get("reduce_only", False)

        # Build Hyperliquid order format
        hl_order = {
            "a": coin,  # Asset
            "b": is_buy,  # Is buy
            "p": limit_px,  # Price
            "s": size,  # Size
            "r": reduce_only,  # Reduce only
            "t": order_type  # Order type
        }

        return hl_order

    async def get_meta_info(self) -> Dict[str, Any]:
        """Get meta information about available assets"""
        async def _api_call():
            return self.info.meta()

        try:
            # Execute with rate limiting if enabled
            if self.rate_limiter:
                meta = await self.rate_limiter.execute(_api_call)
            else:
                meta = _api_call()
            return meta
        except Exception as e:
            logger.error("Failed to get meta info", error=str(e))
            raise TradingError(f"Failed to get meta info: {str(e)}")

    async def get_recent_trades(self, coin: str, count: int = 100) -> List[Dict[str, Any]]:
        """Get recent trades for a coin"""
        try:
            recent_trades = self.info.recent_trades(coin)
            return recent_trades[-count:] if recent_trades else []
        except Exception as e:
            logger.error("Failed to get recent trades", coin=coin, error=str(e))
            raise TradingError(f"Failed to get recent trades: {str(e)}")

    async def test_connection(self) -> bool:
        """Test connection to Hyperliquid API"""
        try:
            # Try to get meta info as a connection test
            meta = await self.get_meta_info()

            if meta and "universe" in meta:
                logger.info("Connection test successful", assets_count=len(meta["universe"]))
                return True
            else:
                logger.warning("Connection test failed - no meta data")
                return False

        except Exception as e:
            logger.error("Connection test failed", error=str(e))
            return False

    def get_client_info(self) -> Dict[str, Any]:
        """Get client configuration info"""
        info = {
            "testnet": self.testnet,
            "base_url": self.base_url,
            "ws_url": self.ws_url,
            "has_api_key": bool(self.api_key),
            "has_private_key": bool(self.private_key),
            "wallet_address": self.wallet.address if self.wallet else None,
            "exchange_initialized": self.exchange is not None,
            "info_client_ready": self.info is not None,
            "rate_limiting_enabled": self.rate_limiter is not None
        }

        if self.rate_limiter:
            info["rate_limiter_status"] = self.rate_limiter.get_comprehensive_status()

        return info

    async def get_rate_limiter_health(self) -> Dict[str, Any]:
        """Get rate limiter health status"""
        if not self.rate_limiter:
            return {"enabled": False, "status": "Rate limiting disabled"}

        return await self.rate_limiter.health_check()

    def reset_rate_limiter_stats(self):
        """Reset rate limiter statistics"""
        if self.rate_limiter:
            self.rate_limiter.reset_stats()
            logger.info("Rate limiter statistics reset")