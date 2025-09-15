"""
Enhanced position tracker for maintaining follower position state with real-time updates.
"""

import asyncio
from typing import Dict, List, Any, Optional, Callable
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from dataclasses import dataclass
import structlog

logger = structlog.get_logger()


@dataclass
class Position:
    """Represents a trading position"""

    coin: str
    size: Decimal
    entry_price: Decimal
    unrealized_pnl: Decimal
    margin_used: Decimal
    side: str  # 'long' or 'short'
    leverage: Decimal
    last_updated: datetime

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "coin": self.coin,
            "size": str(self.size),
            "entry_price": str(self.entry_price),
            "unrealized_pnl": str(self.unrealized_pnl),
            "margin_used": str(self.margin_used),
            "side": self.side,
            "leverage": str(self.leverage),
            "last_updated": self.last_updated.isoformat(),
        }


@dataclass
class PortfolioSummary:
    """Portfolio summary information"""

    total_value: Decimal
    total_margin_used: Decimal
    available_margin: Decimal
    unrealized_pnl: Decimal
    leverage_ratio: Decimal
    position_count: int
    last_updated: datetime


class PositionUpdateCallback:
    """Callback interface for position updates"""

    def __init__(self, callback: Callable[[str, Dict[str, Position]], None]):
        self.callback = callback

    async def __call__(self, user_address: str, positions: Dict[str, Position]):
        """Execute callback with position update"""
        try:
            if asyncio.iscoroutinefunction(self.callback):
                await self.callback(user_address, positions)
            else:
                self.callback(user_address, positions)
        except Exception as e:
            logger.error("Position update callback failed", error=str(e))


class PositionTracker:
    """
    Enhanced position tracker for maintaining follower position state with real-time updates.
    """

    def __init__(self, hyperliquid_client, auto_sync_interval: int = 30):
        self.client = hyperliquid_client
        self.positions: Dict[str, Dict[str, Position]] = {}
        self.portfolio_summaries: Dict[str, PortfolioSummary] = {}
        self.last_update: Dict[str, datetime] = {}
        self.update_callbacks: List[PositionUpdateCallback] = []
        self.auto_sync_interval = auto_sync_interval
        self.sync_tasks: Dict[str, asyncio.Task] = {}
        self.is_running = False

    async def start_tracking(self):
        """Start automatic position tracking"""
        self.is_running = True
        logger.info("Position tracking started")

    async def stop_tracking(self):
        """Stop automatic position tracking"""
        self.is_running = False

        # Cancel all sync tasks
        for task in self.sync_tasks.values():
            if not task.done():
                task.cancel()

        # Wait for tasks to complete
        if self.sync_tasks:
            await asyncio.gather(*self.sync_tasks.values(), return_exceptions=True)

        self.sync_tasks.clear()
        logger.info("Position tracking stopped")

    def register_update_callback(
        self, callback: Callable[[str, Dict[str, Position]], None]
    ):
        """Register callback for position updates"""
        self.update_callbacks.append(PositionUpdateCallback(callback))
        logger.info("Position update callback registered")

    async def add_user_tracking(self, user_address: str) -> bool:
        """Add user to tracking with automatic sync"""
        try:
            # Initial sync
            await self.sync_positions(user_address)

            # Start auto-sync task if not already running
            if user_address not in self.sync_tasks and self.is_running:
                task = asyncio.create_task(self._auto_sync_user(user_address))
                self.sync_tasks[user_address] = task

            logger.info(
                "User added to position tracking", user=user_address[:10] + "..."
            )
            return True

        except Exception as e:
            logger.error("Failed to add user tracking", user=user_address, error=str(e))
            return False

    async def remove_user_tracking(self, user_address: str):
        """Remove user from tracking"""
        # Cancel sync task
        if user_address in self.sync_tasks:
            self.sync_tasks[user_address].cancel()
            del self.sync_tasks[user_address]

        # Remove stored data
        self.positions.pop(user_address, None)
        self.portfolio_summaries.pop(user_address, None)
        self.last_update.pop(user_address, None)

        logger.info(
            "User removed from position tracking", user=user_address[:10] + "..."
        )

    async def sync_positions(
        self, user_address: str, force_update: bool = False
    ) -> Dict[str, Position]:
        """Sync positions from Hyperliquid API"""
        try:
            # Check if we need to update (avoid too frequent calls)
            if not force_update and user_address in self.last_update:
                time_since_update = datetime.utcnow() - self.last_update[user_address]
                if (
                    time_since_update.total_seconds() < 5
                ):  # Min 5 seconds between updates
                    return self.positions.get(user_address, {})

            user_state = await self.client.get_user_state(user_address)

            positions = {}
            portfolio_value = Decimal("0")
            total_margin_used = Decimal("0")
            total_unrealized_pnl = Decimal("0")

            for asset_pos in user_state.get("assetPositions", []):
                pos_data = asset_pos.get("position", {})
                coin = pos_data.get("coin")

                if coin:
                    size = Decimal(str(pos_data.get("szi", "0")))
                    entry_price = Decimal(str(pos_data.get("entryPx", "0")))
                    unrealized_pnl = Decimal(str(pos_data.get("unrealizedPnl", "0")))
                    margin_used = Decimal(str(pos_data.get("marginUsed", "0")))

                    # Calculate side and leverage
                    side = "long" if size >= 0 else "short"
                    leverage = Decimal("1")
                    if margin_used > 0 and entry_price > 0:
                        position_value = abs(size) * entry_price
                        leverage = position_value / margin_used

                    position = Position(
                        coin=coin,
                        size=abs(size),
                        entry_price=entry_price,
                        unrealized_pnl=unrealized_pnl,
                        margin_used=margin_used,
                        side=side,
                        leverage=leverage,
                        last_updated=datetime.utcnow(),
                    )

                    positions[coin] = position
                    total_margin_used += margin_used
                    total_unrealized_pnl += unrealized_pnl

            # Get portfolio summary data
            cross_margin = user_state.get("crossMarginSummary", {})
            account_value = Decimal(str(cross_margin.get("accountValue", "0")))

            # Create portfolio summary
            portfolio_summary = PortfolioSummary(
                total_value=account_value,
                total_margin_used=total_margin_used,
                available_margin=account_value - total_margin_used,
                unrealized_pnl=total_unrealized_pnl,
                leverage_ratio=(
                    total_margin_used / account_value
                    if account_value > 0
                    else Decimal("0")
                ),
                position_count=len(positions),
                last_updated=datetime.utcnow(),
            )

            # Store positions and portfolio summary
            old_positions = self.positions.get(user_address, {})
            self.positions[user_address] = positions
            self.portfolio_summaries[user_address] = portfolio_summary
            self.last_update[user_address] = datetime.utcnow()

            # Check for position changes and trigger callbacks
            if self._positions_changed(old_positions, positions):
                await self._notify_position_updates(user_address, positions)

            logger.info(
                "Positions synced",
                user=user_address[:10] + "...",
                positions=list(positions.keys()),
                account_value=str(account_value),
                unrealized_pnl=str(total_unrealized_pnl),
            )

            return positions

        except Exception as e:
            logger.error("Failed to sync positions", user=user_address, error=str(e))
            raise

    async def get_current_positions(self, user_address: str) -> Dict[str, Position]:
        """Get current positions for user"""
        if user_address not in self.positions:
            await self.sync_positions(user_address)

        return self.positions.get(user_address, {})

    async def get_position(self, user_address: str, coin: str) -> Optional[Position]:
        """Get specific position for user and coin"""
        positions = await self.get_current_positions(user_address)
        return positions.get(coin)

    async def get_portfolio_summary(
        self, user_address: str
    ) -> Optional[PortfolioSummary]:
        """Get portfolio summary for user"""
        if user_address not in self.portfolio_summaries:
            await self.sync_positions(user_address)

        return self.portfolio_summaries.get(user_address)

    async def calculate_position_pnl(
        self, user_address: str, coin: str, current_price: Decimal
    ) -> Optional[Decimal]:
        """Calculate PnL for a specific position at current price"""
        position = await self.get_position(user_address, coin)
        if not position:
            return None

        if position.side == "long":
            pnl = (current_price - position.entry_price) * position.size
        else:  # short
            pnl = (position.entry_price - current_price) * position.size

        return pnl.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)

    async def get_positions_by_coin(self, coin: str) -> Dict[str, Position]:
        """Get all positions for a specific coin across all users"""
        coin_positions = {}

        for user_address, positions in self.positions.items():
            if coin in positions:
                coin_positions[user_address] = positions[coin]

        return coin_positions

    async def get_total_exposure(self, coin: str) -> Decimal:
        """Get total exposure for a coin across all tracked users"""
        total_exposure = Decimal("0")

        for user_address, positions in self.positions.items():
            if coin in positions:
                position = positions[coin]
                exposure = position.size * position.entry_price
                total_exposure += exposure

        return total_exposure

    def get_tracking_status(self) -> Dict[str, Any]:
        """Get comprehensive position tracking status"""
        active_tasks = sum(1 for task in self.sync_tasks.values() if not task.done())

        return {
            "is_running": self.is_running,
            "tracked_users": list(self.positions.keys()),
            "total_positions": sum(len(pos) for pos in self.positions.values()),
            "active_sync_tasks": active_tasks,
            "update_callbacks": len(self.update_callbacks),
            "last_sync_times": {
                user: update_time.isoformat()
                for user, update_time in self.last_update.items()
            },
            "portfolio_summaries": {
                user: {
                    "total_value": str(summary.total_value),
                    "unrealized_pnl": str(summary.unrealized_pnl),
                    "position_count": summary.position_count,
                    "leverage_ratio": str(summary.leverage_ratio),
                }
                for user, summary in self.portfolio_summaries.items()
            },
        }

    async def _auto_sync_user(self, user_address: str):
        """Auto-sync positions for a user at regular intervals"""
        while self.is_running:
            try:
                await asyncio.sleep(self.auto_sync_interval)
                if self.is_running:  # Check again after sleep
                    await self.sync_positions(user_address)
            except asyncio.CancelledError:
                logger.debug(
                    "Auto-sync cancelled for user", user=user_address[:10] + "..."
                )
                break
            except Exception as e:
                logger.error(
                    "Auto-sync failed for user", user=user_address, error=str(e)
                )
                # Continue running despite errors
                await asyncio.sleep(5)  # Wait before retrying

    def _positions_changed(
        self, old_positions: Dict[str, Position], new_positions: Dict[str, Position]
    ) -> bool:
        """Check if positions have changed significantly"""
        if set(old_positions.keys()) != set(new_positions.keys()):
            return True

        for coin, new_pos in new_positions.items():
            old_pos = old_positions.get(coin)
            if not old_pos:
                return True

            # Check for significant changes
            if abs(new_pos.size - old_pos.size) > Decimal("0.001") or abs(
                new_pos.unrealized_pnl - old_pos.unrealized_pnl
            ) > Decimal("1.0"):
                return True

        return False

    async def _notify_position_updates(
        self, user_address: str, positions: Dict[str, Position]
    ):
        """Notify all registered callbacks of position updates"""
        for callback in self.update_callbacks:
            try:
                await callback(user_address, positions)
            except Exception as e:
                logger.error("Position update notification failed", error=str(e))
