"""
Portfolio management for risk calculations.
"""

from typing import Dict, Optional, List
from decimal import Decimal
from datetime import datetime
import structlog
from dataclasses import dataclass

logger = structlog.get_logger()


@dataclass
class Position:
    """Individual position in portfolio"""

    symbol: str
    size: Decimal
    entry_price: Decimal
    current_price: Decimal
    side: str  # 'long' or 'short'
    unrealized_pnl: Decimal = Decimal("0")

    def __post_init__(self):
        self.update_unrealized_pnl()

    def update_unrealized_pnl(self):
        """Update unrealized P&L based on current price"""
        if self.side == "long":
            self.unrealized_pnl = (self.current_price - self.entry_price) * self.size
        else:
            self.unrealized_pnl = (self.entry_price - self.current_price) * self.size


@dataclass
class PortfolioSummary:
    """Portfolio summary for risk management"""

    total_value: Decimal
    cash_balance: Decimal
    positions_value: Decimal
    total_exposure: Decimal
    unrealized_pnl: Decimal
    daily_pnl: Decimal
    leverage: Decimal
    margin_used: Decimal
    margin_available: Decimal


class PortfolioManager:
    """Manages portfolio state and calculations for risk management"""

    def __init__(self, hyperliquid_client=None, db_manager=None):
        self.hyperliquid_client = hyperliquid_client
        self.db_manager = db_manager
        self._positions_cache = {}
        self._portfolio_cache = {}
        self._last_update = {}

    async def get_portfolio_value(self, telegram_id: int) -> Decimal:
        """Get total portfolio value for user"""
        try:
            # Try to get from API first
            if self.hyperliquid_client:
                user_state = await self._get_user_state(telegram_id)
                if user_state and "crossMarginSummary" in user_state:
                    account_value = user_state["crossMarginSummary"].get(
                        "accountValue", "0"
                    )
                    return Decimal(str(account_value))

            # Fallback to cached value or default
            if telegram_id in self._portfolio_cache:
                return self._portfolio_cache[telegram_id].total_value

            # Default value for testing - higher amount for crypto trading
            return Decimal("100000")

        except Exception as e:
            logger.error(
                "Error getting portfolio value", telegram_id=telegram_id, error=str(e)
            )
            return Decimal("100000")  # Safe default for crypto trading

    async def get_account_balance(self, telegram_id: int) -> Decimal:
        """Get account balance for user"""
        try:
            if self.hyperliquid_client:
                user_state = await self._get_user_state(telegram_id)
                if user_state and "crossMarginSummary" in user_state:
                    account_value = user_state["crossMarginSummary"].get(
                        "accountValue", "0"
                    )
                    return Decimal(str(account_value))

            # Fallback
            return await self.get_portfolio_value(telegram_id)

        except Exception as e:
            logger.error(
                "Error getting account balance", telegram_id=telegram_id, error=str(e)
            )
            return Decimal("10000")

    async def get_current_position(self, telegram_id: int, symbol: str) -> Decimal:
        """Get current position size for specific symbol"""
        try:
            positions = await self.get_positions(telegram_id)
            for position in positions:
                if position.symbol == symbol:
                    return position.size
            return Decimal("0")

        except Exception as e:
            logger.error(
                "Error getting current position",
                telegram_id=telegram_id,
                symbol=symbol,
                error=str(e),
            )
            return Decimal("0")

    async def get_total_exposure(self, telegram_id: int) -> Decimal:
        """Get total portfolio exposure value"""
        try:
            positions = await self.get_positions(telegram_id)
            total_exposure = Decimal("0")

            for position in positions:
                position_value = abs(position.size) * position.current_price
                total_exposure += position_value

            return total_exposure

        except Exception as e:
            logger.error(
                "Error calculating total exposure",
                telegram_id=telegram_id,
                error=str(e),
            )
            return Decimal("0")

    async def get_positions(self, telegram_id: int) -> List[Position]:
        """Get all current positions for user"""
        try:
            # Check cache first
            if telegram_id in self._positions_cache:
                last_update = self._last_update.get(telegram_id, datetime.min)
                if (datetime.utcnow() - last_update).seconds < 30:  # 30 second cache
                    return self._positions_cache[telegram_id]

            positions = []

            if self.hyperliquid_client:
                user_state = await self._get_user_state(telegram_id)
                if user_state and "assetPositions" in user_state:
                    for pos_data in user_state["assetPositions"]:
                        if pos_data.get("position", {}).get("szi", "0") != "0":
                            position = Position(
                                symbol=pos_data["position"]["coin"],
                                size=Decimal(pos_data["position"]["szi"]),
                                entry_price=Decimal(
                                    pos_data["position"]["entryPx"] or "0"
                                ),
                                current_price=Decimal(
                                    pos_data.get(
                                        "markPx", pos_data["position"]["entryPx"] or "0"
                                    )
                                ),
                                side=(
                                    "long"
                                    if Decimal(pos_data["position"]["szi"]) > 0
                                    else "short"
                                ),
                            )
                            positions.append(position)

            # Update cache
            self._positions_cache[telegram_id] = positions
            self._last_update[telegram_id] = datetime.utcnow()

            return positions

        except Exception as e:
            logger.error(
                "Error getting positions", telegram_id=telegram_id, error=str(e)
            )
            return []

    async def get_portfolio_summary(self, telegram_id: int) -> PortfolioSummary:
        """Get comprehensive portfolio summary"""
        try:
            positions = await self.get_positions(telegram_id)
            total_value = await self.get_portfolio_value(telegram_id)
            cash_balance = await self.get_account_balance(telegram_id)

            # Calculate position values and P&L
            positions_value = Decimal("0")
            unrealized_pnl = Decimal("0")
            total_exposure = Decimal("0")

            for position in positions:
                position_value = abs(position.size) * position.current_price
                positions_value += position_value
                total_exposure += position_value
                unrealized_pnl += position.unrealized_pnl

            # Calculate leverage
            leverage = (
                total_exposure / cash_balance if cash_balance > 0 else Decimal("0")
            )

            # For margin calculations (simplified)
            margin_used = total_exposure / 10  # Assuming 10x max leverage
            margin_available = cash_balance - margin_used

            # Daily P&L (would need historical data for accurate calculation)
            daily_pnl = Decimal("0")  # Placeholder

            summary = PortfolioSummary(
                total_value=total_value,
                cash_balance=cash_balance,
                positions_value=positions_value,
                total_exposure=total_exposure,
                unrealized_pnl=unrealized_pnl,
                daily_pnl=daily_pnl,
                leverage=leverage,
                margin_used=margin_used,
                margin_available=margin_available,
            )

            # Cache the summary
            self._portfolio_cache[telegram_id] = summary

            logger.info(
                "Portfolio summary calculated",
                telegram_id=telegram_id,
                total_value=str(total_value),
                total_exposure=str(total_exposure),
                leverage=str(leverage),
            )

            return summary

        except Exception as e:
            logger.error(
                "Error calculating portfolio summary",
                telegram_id=telegram_id,
                error=str(e),
            )
            # Return safe defaults
            return PortfolioSummary(
                total_value=Decimal("10000"),
                cash_balance=Decimal("10000"),
                positions_value=Decimal("0"),
                total_exposure=Decimal("0"),
                unrealized_pnl=Decimal("0"),
                daily_pnl=Decimal("0"),
                leverage=Decimal("0"),
                margin_used=Decimal("0"),
                margin_available=Decimal("10000"),
            )

    async def update_position(
        self, telegram_id: int, symbol: str, size_change: Decimal, price: Decimal
    ):
        """Update position after trade execution"""
        try:
            # Work directly with the cache to avoid issues with list copies
            if telegram_id not in self._positions_cache:
                self._positions_cache[telegram_id] = []

            positions = self._positions_cache[telegram_id]

            # Find existing position or create new one
            position_found = False
            for i, position in enumerate(positions):
                if position.symbol == symbol:
                    # Update existing position
                    old_size = position.size
                    new_size = old_size + size_change

                    if new_size == 0:
                        # Position closed - remove from cache
                        del positions[i]
                    else:
                        # Update position size and entry price (weighted average)
                        if old_size == 0:
                            position.entry_price = price
                        else:
                            total_cost = (old_size * position.entry_price) + (
                                size_change * price
                            )
                            position.entry_price = total_cost / new_size

                        position.size = new_size
                        position.side = "long" if new_size > 0 else "short"
                        position.update_unrealized_pnl()

                    position_found = True
                    break

            if not position_found and size_change != 0:
                # Create new position
                new_position = Position(
                    symbol=symbol,
                    size=size_change,
                    entry_price=price,
                    current_price=price,
                    side="long" if size_change > 0 else "short",
                )
                positions.append(new_position)

            # Update timestamp
            self._last_update[telegram_id] = datetime.utcnow()

            logger.info(
                "Position updated",
                telegram_id=telegram_id,
                symbol=symbol,
                size_change=str(size_change),
                price=str(price),
            )

        except Exception as e:
            logger.error(
                "Error updating position", telegram_id=telegram_id, error=str(e)
            )

    async def _get_user_state(self, telegram_id: int) -> Optional[Dict]:
        """Get user state from Hyperliquid API"""
        if not self.hyperliquid_client:
            return None

        try:
            # Get user's wallet address from database
            if self.db_manager:
                query = "SELECT wallet_address FROM users WHERE telegram_id = ?"
                result = await self.db_manager.execute_query(query, (telegram_id,))
                if result:
                    wallet_address = result[0]["wallet_address"]
                    return await self.hyperliquid_client.get_user_state(wallet_address)

            return None

        except Exception as e:
            logger.error(
                "Error getting user state", telegram_id=telegram_id, error=str(e)
            )
            return None

    def clear_cache(self, telegram_id: int = None):
        """Clear cached data"""
        if telegram_id:
            self._positions_cache.pop(telegram_id, None)
            self._portfolio_cache.pop(telegram_id, None)
            self._last_update.pop(telegram_id, None)
        else:
            self._positions_cache.clear()
            self._portfolio_cache.clear()
            self._last_update.clear()
