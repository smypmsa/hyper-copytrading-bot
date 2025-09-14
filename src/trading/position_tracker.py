"""
Position tracker for maintaining follower position state.
"""
import asyncio
from typing import Dict, List, Any, Optional
from decimal import Decimal
from datetime import datetime, timedelta
import structlog

logger = structlog.get_logger()


class PositionTracker:
    """
    Maintains follower position state and synchronization.
    """

    def __init__(self, hyperliquid_client):
        self.client = hyperliquid_client
        self.positions = {}
        self.last_update = {}

    async def sync_positions(self, user_address: str) -> Dict[str, Any]:
        """Sync positions from Hyperliquid with dummy data"""
        await asyncio.sleep(0.1)

        user_state = await self.client.get_user_state(user_address)

        positions = {}
        for asset_pos in user_state.get("assetPositions", []):
            pos = asset_pos.get("position", {})
            coin = pos.get("coin")

            if coin:
                positions[coin] = {
                    "coin": coin,
                    "size": pos.get("szi", "0"),
                    "entry_price": pos.get("entryPx", "0"),
                    "unrealized_pnl": pos.get("unrealizedPnl", "0"),
                    "margin_used": pos.get("marginUsed", "0"),
                    "last_updated": datetime.utcnow().isoformat()
                }

        self.positions[user_address] = positions
        self.last_update[user_address] = datetime.utcnow()

        logger.info("Positions synced", user=user_address, positions=list(positions.keys()))
        return positions

    async def get_current_positions(self, user_address: str) -> Dict[str, Any]:
        """Get current positions for user"""
        if user_address not in self.positions:
            await self.sync_positions(user_address)

        return self.positions.get(user_address, {})

    def get_tracking_status(self) -> Dict[str, Any]:
        """Get position tracking status"""
        return {
            "tracked_users": list(self.positions.keys()),
            "total_positions": sum(len(pos) for pos in self.positions.values()),
            "last_sync_times": {
                user: update_time.isoformat()
                for user, update_time in self.last_update.items()
            }
        }