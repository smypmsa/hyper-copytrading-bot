"""
Hyperliquid API client wrapper with testnet support.
"""
import asyncio
from typing import Dict, List, Any, Optional
from decimal import Decimal
import structlog

logger = structlog.get_logger()


class TradingError(Exception):
    """Base trading error with correlation ID"""
    def __init__(self, message: str, correlation_id: str = None):
        import uuid
        self.correlation_id = correlation_id or str(uuid.uuid4())
        super().__init__(f"{message} [ID: {self.correlation_id}]")


class HyperliquidClient:
    """
    Wrapper for Hyperliquid Python SDK with testnet support and dummy data.
    """

    def __init__(self, api_key: str = None, testnet: bool = True):
        self.api_key = api_key
        self.testnet = testnet
        self.base_url = "https://api.hyperliquid-testnet.xyz" if testnet else "https://api.hyperliquid.xyz"
        self.ws_url = "wss://api.hyperliquid-testnet.xyz/ws" if testnet else "wss://api.hyperliquid.xyz/ws"

    async def get_user_state(self, user_address: str) -> Dict[str, Any]:
        """Get user account state with dummy data"""
        await asyncio.sleep(0.1)  # Simulate API delay

        return {
            "assetPositions": [
                {
                    "position": {
                        "coin": "ETH",
                        "entryPx": "2500.0",
                        "leverage": {"type": "cross", "value": 1},
                        "liquidationPx": None,
                        "marginUsed": "2500.0",
                        "positionValue": "2500.0",
                        "returnOnEquity": "0.0",
                        "szi": "1.0",
                        "unrealizedPnl": "0.0"
                    },
                    "type": "oneWay"
                }
            ],
            "crossMarginSummary": {
                "accountValue": "10000.0",
                "totalMarginUsed": "2500.0",
                "totalNtlPos": "2500.0",
                "totalRawUsd": "7500.0"
            },
            "withdrawable": "7500.0"
        }

    async def get_open_orders(self, user_address: str) -> List[Dict[str, Any]]:
        """Get open orders with dummy data"""
        await asyncio.sleep(0.05)

        return [
            {
                "coin": "ETH",
                "side": "B",
                "limitPx": "2480.0",
                "sz": "0.5",
                "oid": 123456,
                "timestamp": 1640995200000,
                "origSz": "0.5"
            }
        ]

    async def place_order(self, order_request: Dict[str, Any]) -> Dict[str, Any]:
        """Place order with dummy response"""
        await asyncio.sleep(0.2)  # Simulate order execution delay

        logger.info("Placing dummy order", order=order_request)

        return {
            "status": "ok",
            "response": {
                "type": "order",
                "data": {
                    "statuses": [
                        {
                            "resting": {
                                "oid": 789012
                            }
                        }
                    ]
                }
            }
        }

    async def cancel_order(self, oid: int, coin: str) -> Dict[str, Any]:
        """Cancel order with dummy response"""
        await asyncio.sleep(0.1)

        return {
            "status": "ok",
            "response": {
                "type": "cancel",
                "data": {
                    "statuses": ["success"]
                }
            }
        }

    async def get_market_data(self, coin: str) -> Dict[str, Any]:
        """Get market data with dummy prices"""
        await asyncio.sleep(0.05)

        # Dummy market data
        dummy_prices = {
            "ETH": "2500.0",
            "BTC": "45000.0",
            "SOL": "100.0"
        }

        return {
            "coin": coin,
            "markPx": dummy_prices.get(coin, "100.0"),
            "midPx": dummy_prices.get(coin, "100.0"),
            "prevDayPx": dummy_prices.get(coin, "95.0"),
            "dayNtlVlm": "1000000.0"
        }

    async def get_fills(self, user_address: str) -> List[Dict[str, Any]]:
        """Get recent fills with dummy data"""
        await asyncio.sleep(0.1)

        return [
            {
                "coin": "ETH",
                "px": "2500.0",
                "sz": "1.0",
                "side": "B",
                "time": 1640995200000,
                "oid": 123456,
                "crossed": False,
                "fee": "2.5"
            }
        ]