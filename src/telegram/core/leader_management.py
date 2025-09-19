"""
Leader management operations for copy trading.

This module handles CRUD operations for trading leaders,
separated from UI concerns for better maintainability.
"""

from typing import Any, Dict, List, Optional

import structlog

logger = structlog.get_logger()


class LeaderManager:
    """Handles leader-related database operations and business logic."""

    def __init__(self, database_manager: Any) -> None:
        self.db = database_manager

    async def add_leader(
        self,
        user_id: int,
        leader_address: str,
        copy_ratio: float,
        leader_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Add a new leader for a user.

        Args:
            user_id: User ID
            leader_address: Leader's wallet address
            copy_ratio: Copy ratio (0.0 to 1.0)
            leader_name: Optional display name for the leader

        Returns:
            Dict with operation result and leader data

        Raises:
            ValueError: If validation fails
            Exception: If database operation fails
        """
        # Validate input
        if not leader_address or len(leader_address) < 10:
            raise ValueError("Invalid leader address format")

        if not (0.0 <= copy_ratio <= 1.0):
            raise ValueError("Copy ratio must be between 0% and 100%")

        try:
            # Check if leader already exists for this user
            existing_leaders = await self.get_user_leaders(user_id)
            for leader in existing_leaders:
                if leader.get("leader_address", "").lower() == leader_address.lower():
                    raise ValueError("Leader already added to your list")

            # Add leader to database
            leader_data = {
                "user_id": user_id,
                "leader_address": leader_address,
                "copy_ratio": copy_ratio,
                "leader_name": leader_name or f"Leader {leader_address[:8]}...",
                "is_active": True,
                "created_at": "now()"
            }

            # Insert into database (method name may vary based on your DB implementation)
            leader_id = await self.db.add_leader_subscription(leader_data)

            logger.info(
                "Leader added successfully",
                user_id=user_id,
                leader_id=leader_id,
                leader_address=leader_address[:8] + "...",
                copy_ratio=copy_ratio
            )

            return {
                "success": True,
                "leader_id": leader_id,
                "leader_data": leader_data
            }

        except ValueError:
            raise  # Re-raise validation errors
        except Exception as e:
            logger.error(
                "Failed to add leader",
                user_id=user_id,
                leader_address=leader_address[:8] + "...",
                error=str(e)
            )
            raise Exception(f"Failed to add leader: {str(e)}")

    async def remove_leader(self, user_id: int, leader_id: str) -> Dict[str, Any]:
        """
        Remove a leader for a user.

        Args:
            user_id: User ID
            leader_id: Leader ID to remove

        Returns:
            Dict with operation result

        Raises:
            ValueError: If leader not found
            Exception: If database operation fails
        """
        try:
            # Verify leader belongs to user
            leader_data = await self.get_leader_by_id(leader_id, user_id)
            if not leader_data:
                raise ValueError("Leader not found or doesn't belong to you")

            # Remove from database
            success = await self.db.remove_leader_subscription(leader_id, user_id)

            if success:
                logger.info(
                    "Leader removed successfully",
                    user_id=user_id,
                    leader_id=leader_id
                )
                return {"success": True, "removed_leader": leader_data}
            else:
                raise Exception("Failed to remove leader from database")

        except ValueError:
            raise  # Re-raise validation errors
        except Exception as e:
            logger.error(
                "Failed to remove leader",
                user_id=user_id,
                leader_id=leader_id,
                error=str(e)
            )
            raise Exception(f"Failed to remove leader: {str(e)}")

    async def update_leader_ratio(
        self,
        user_id: int,
        leader_id: str,
        new_ratio: float
    ) -> Dict[str, Any]:
        """
        Update copy ratio for a leader.

        Args:
            user_id: User ID
            leader_id: Leader ID
            new_ratio: New copy ratio (0.0 to 1.0)

        Returns:
            Dict with operation result

        Raises:
            ValueError: If validation fails
            Exception: If database operation fails
        """
        # Validate ratio
        if not (0.0 <= new_ratio <= 1.0):
            raise ValueError("Copy ratio must be between 0% and 100%")

        try:
            # Verify leader belongs to user
            leader_data = await self.get_leader_by_id(leader_id, user_id)
            if not leader_data:
                raise ValueError("Leader not found or doesn't belong to you")

            # Update ratio in database
            success = await self.db.update_leader_copy_ratio(leader_id, user_id, new_ratio)

            if success:
                logger.info(
                    "Leader ratio updated",
                    user_id=user_id,
                    leader_id=leader_id,
                    old_ratio=leader_data.get("copy_ratio"),
                    new_ratio=new_ratio
                )
                return {
                    "success": True,
                    "leader_id": leader_id,
                    "old_ratio": leader_data.get("copy_ratio"),
                    "new_ratio": new_ratio
                }
            else:
                raise Exception("Failed to update ratio in database")

        except ValueError:
            raise  # Re-raise validation errors
        except Exception as e:
            logger.error(
                "Failed to update leader ratio",
                user_id=user_id,
                leader_id=leader_id,
                new_ratio=new_ratio,
                error=str(e)
            )
            raise Exception(f"Failed to update leader ratio: {str(e)}")

    async def toggle_leader_status(
        self,
        user_id: int,
        leader_id: str,
        is_active: bool
    ) -> Dict[str, Any]:
        """
        Toggle leader active/inactive status.

        Args:
            user_id: User ID
            leader_id: Leader ID
            is_active: New active status

        Returns:
            Dict with operation result

        Raises:
            ValueError: If leader not found
            Exception: If database operation fails
        """
        try:
            # Verify leader belongs to user
            leader_data = await self.get_leader_by_id(leader_id, user_id)
            if not leader_data:
                raise ValueError("Leader not found or doesn't belong to you")

            # Update status in database
            success = await self.db.toggle_subscription_status(leader_id, is_active)

            if success:
                status_text = "activated" if is_active else "deactivated"
                logger.info(
                    f"Leader {status_text}",
                    user_id=user_id,
                    leader_id=leader_id,
                    is_active=is_active
                )
                return {
                    "success": True,
                    "leader_id": leader_id,
                    "is_active": is_active,
                    "leader_data": leader_data
                }
            else:
                raise Exception("Failed to update leader status in database")

        except ValueError:
            raise  # Re-raise validation errors
        except Exception as e:
            logger.error(
                "Failed to toggle leader status",
                user_id=user_id,
                leader_id=leader_id,
                is_active=is_active,
                error=str(e)
            )
            raise Exception(f"Failed to toggle leader status: {str(e)}")

    async def get_user_leaders(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Get all leaders for a user.

        Args:
            user_id: User ID

        Returns:
            List of leader dictionaries

        Raises:
            Exception: If database operation fails
        """
        try:
            leaders = await self.db.get_user_subscriptions(user_id)
            return leaders or []

        except Exception as e:
            logger.error(
                "Failed to get user leaders",
                user_id=user_id,
                error=str(e)
            )
            raise Exception(f"Failed to get user leaders: {str(e)}")

    async def get_leader_by_id(
        self,
        leader_id: str,
        user_id: int
    ) -> Optional[Dict[str, Any]]:
        """
        Get a specific leader by ID for a user.

        Args:
            leader_id: Leader ID
            user_id: User ID

        Returns:
            Leader data dict or None if not found

        Raises:
            Exception: If database operation fails
        """
        try:
            leaders = await self.get_user_leaders(user_id)
            for leader in leaders:
                if str(leader.get("id")) == str(leader_id) or \
                   str(leader.get("leader_id")) == str(leader_id):
                    return leader
            return None

        except Exception as e:
            logger.error(
                "Failed to get leader by ID",
                leader_id=leader_id,
                user_id=user_id,
                error=str(e)
            )
            raise Exception(f"Failed to get leader by ID: {str(e)}")

    async def get_active_leaders_count(self, user_id: int) -> Dict[str, int]:
        """
        Get count of active vs inactive leaders for a user.

        Args:
            user_id: User ID

        Returns:
            Dict with active, inactive, and total counts
        """
        try:
            leaders = await self.get_user_leaders(user_id)
            active_count = sum(1 for leader in leaders if leader.get("is_active", False))
            total_count = len(leaders)
            inactive_count = total_count - active_count

            return {
                "active": active_count,
                "inactive": inactive_count,
                "total": total_count
            }

        except Exception as e:
            logger.error(
                "Failed to get leader counts",
                user_id=user_id,
                error=str(e)
            )
            return {"active": 0, "inactive": 0, "total": 0}

    def validate_leader_address(self, address: str) -> bool:
        """
        Validate leader address format.

        Args:
            address: Leader address to validate

        Returns:
            True if valid, False otherwise
        """
        if not address:
            return False

        # Basic validation for Ethereum-style addresses
        if len(address) != 42:
            return False

        if not address.startswith("0x"):
            return False

        # Check if rest of address is hexadecimal
        try:
            int(address[2:], 16)
            return True
        except ValueError:
            return False

    def validate_copy_ratio(self, ratio: float) -> bool:
        """
        Validate copy ratio value.

        Args:
            ratio: Copy ratio to validate

        Returns:
            True if valid, False otherwise
        """
        return isinstance(ratio, (int, float)) and 0.0 <= ratio <= 1.0