"""
P&L calculation engine for real-time and historical performance tracking.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import structlog

logger = structlog.get_logger()


class PnLCalculator:
    """
    Real-time P&L calculation engine for positions and trades.

    Handles:
    - Real-time unrealized P&L computation
    - Historical realized P&L tracking
    - Position-level P&L calculation
    - Portfolio-level P&L aggregation
    - Leader vs follower performance comparison
    """

    def __init__(self, db_manager):
        self.db = db_manager

    def calculate_unrealized_pnl(
        self,
        position_size: str,
        entry_price: str,
        current_price: str,
        side: str = "long"
    ) -> Decimal:
        """
        Calculate unrealized P&L for a position.

        Args:
            position_size: Position size (positive for long, negative for short)
            entry_price: Entry price of position
            current_price: Current market price
            side: Position side ("long" or "short"), optional if size indicates direction

        Returns:
            Unrealized P&L as Decimal
        """
        try:
            size = Decimal(str(position_size))
            entry = Decimal(str(entry_price))
            current = Decimal(str(current_price))

            if size == 0:
                return Decimal('0')

            # Calculate P&L based on position direction
            # Positive size = long position, negative size = short position
            if size > 0:  # Long position
                pnl = size * (current - entry)
            else:  # Short position
                pnl = size * (current - entry)  # size is negative, so this works correctly

            return pnl.quantize(Decimal('0.00000001'), rounding=ROUND_HALF_UP)

        except Exception as e:
            logger.error("Unrealized P&L calculation failed", error=str(e))
            return Decimal('0')

    def calculate_realized_pnl(
        self,
        entry_price: str,
        exit_price: str,
        position_size: str,
        fees: str = "0"
    ) -> Decimal:
        """
        Calculate realized P&L for a closed trade.

        Args:
            entry_price: Entry price of trade
            exit_price: Exit price of trade
            position_size: Size of position traded
            fees: Trading fees incurred

        Returns:
            Realized P&L as Decimal (including fees)
        """
        try:
            entry = Decimal(str(entry_price))
            exit_price_dec = Decimal(str(exit_price))
            size = Decimal(str(position_size))
            fees_dec = Decimal(str(fees))

            if size == 0:
                return Decimal('0')

            # Calculate gross P&L
            if size > 0:  # Long position
                gross_pnl = size * (exit_price_dec - entry)
            else:  # Short position
                gross_pnl = size * (exit_price_dec - entry)

            # Subtract fees
            net_pnl = gross_pnl - fees_dec

            return net_pnl.quantize(Decimal('0.00000001'), rounding=ROUND_HALF_UP)

        except Exception as e:
            logger.error("Realized P&L calculation failed", error=str(e))
            return Decimal('0')

    async def update_position_pnl(
        self,
        telegram_id: int,
        symbol: str,
        current_price: str,
        mark_price: str = None
    ) -> bool:
        """
        Update unrealized P&L for a specific position.

        Args:
            telegram_id: User's telegram ID
            symbol: Trading symbol
            current_price: Current market price
            mark_price: Mark price for margin calculations (optional)

        Returns:
            True if update successful, False otherwise
        """
        try:
            # Get current position
            positions = await self.db.get_open_positions(telegram_id)
            position = next((p for p in positions if p['symbol'] == symbol), None)

            if not position:
                logger.warning("Position not found for P&L update",
                             telegram_id=telegram_id, symbol=symbol)
                return False

            # Calculate unrealized P&L
            unrealized_pnl = self.calculate_unrealized_pnl(
                position['size'],
                position['entry_price'],
                current_price
            )

            # Update position in database
            success = await self.db.update_position_pnl(
                telegram_id,
                symbol,
                current_price,
                str(unrealized_pnl),
                mark_price
            )

            if success:
                logger.debug("Position P&L updated",
                           telegram_id=telegram_id,
                           symbol=symbol,
                           unrealized_pnl=str(unrealized_pnl))

            return success

        except Exception as e:
            logger.error("Position P&L update failed",
                        telegram_id=telegram_id,
                        symbol=symbol,
                        error=str(e))
            return False

    async def calculate_portfolio_pnl(self, telegram_id: int) -> Dict[str, Decimal]:
        """
        Calculate total portfolio P&L for a user.

        Args:
            telegram_id: User's telegram ID

        Returns:
            Dictionary with portfolio P&L metrics:
            - total_unrealized: Total unrealized P&L across all positions
            - total_realized: Total realized P&L from closed trades
            - total_pnl: Combined P&L
            - position_count: Number of open positions
        """
        try:
            # Get open positions
            positions = await self.db.get_open_positions(telegram_id)

            # Calculate total unrealized P&L
            total_unrealized = Decimal('0')
            for position in positions:
                unrealized = Decimal(str(position.get('unrealized_pnl', '0')))
                total_unrealized += unrealized

            # Get realized P&L from trades (last 30 days for performance)
            thirty_days_ago = datetime.utcnow() - timedelta(days=30)
            trades = await self.db.get_user_trades(telegram_id, limit=1000)

            total_realized = Decimal('0')
            for trade in trades:
                # Filter to recent trades and completed ones
                if (trade.get('status') == 'filled' and
                    trade.get('timestamp') and
                    isinstance(trade['timestamp'], str)):
                    try:
                        trade_time = datetime.fromisoformat(trade['timestamp'].replace('Z', '+00:00'))
                        if trade_time >= thirty_days_ago:
                            realized = Decimal(str(trade.get('pnl', '0')))
                            total_realized += realized
                    except Exception:
                        # Skip trades with invalid timestamps
                        continue

            total_pnl = total_unrealized + total_realized

            return {
                'total_unrealized': total_unrealized,
                'total_realized': total_realized,
                'total_pnl': total_pnl,
                'position_count': len(positions)
            }

        except Exception as e:
            logger.error("Portfolio P&L calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return {
                'total_unrealized': Decimal('0'),
                'total_realized': Decimal('0'),
                'total_pnl': Decimal('0'),
                'position_count': 0
            }

    async def calculate_daily_pnl(
        self,
        telegram_id: int,
        date: datetime = None
    ) -> Dict[str, Decimal]:
        """
        Calculate P&L for a specific day.

        Args:
            telegram_id: User's telegram ID
            date: Date to calculate P&L for (defaults to today)

        Returns:
            Dictionary with daily P&L metrics
        """
        try:
            if date is None:
                date = datetime.utcnow().date()

            # Get trades for the specific date
            trades = await self.db.get_user_trades(telegram_id, limit=1000)

            daily_realized = Decimal('0')
            daily_volume = Decimal('0')
            trade_count = 0

            for trade in trades:
                if (trade.get('timestamp') and
                    isinstance(trade['timestamp'], str)):
                    try:
                        trade_time = datetime.fromisoformat(trade['timestamp'].replace('Z', '+00:00'))
                        if trade_time.date() == date and trade.get('status') == 'filled':
                            # Add to daily metrics
                            trade_pnl = Decimal(str(trade.get('pnl', '0')))
                            trade_size = Decimal(str(trade.get('size', '0')))
                            trade_price = Decimal(str(trade.get('price', '0')))

                            daily_realized += trade_pnl
                            daily_volume += abs(trade_size * trade_price)
                            trade_count += 1
                    except Exception:
                        continue

            return {
                'daily_realized_pnl': daily_realized,
                'daily_volume': daily_volume,
                'daily_trade_count': trade_count,
                'date': date
            }

        except Exception as e:
            logger.error("Daily P&L calculation failed",
                        telegram_id=telegram_id,
                        date=date,
                        error=str(e))
            return {
                'daily_realized_pnl': Decimal('0'),
                'daily_volume': Decimal('0'),
                'daily_trade_count': 0,
                'date': date or datetime.utcnow().date()
            }

    def calculate_percentage_return(
        self,
        pnl: str,
        initial_capital: str
    ) -> Decimal:
        """
        Calculate percentage return from P&L and initial capital.

        Args:
            pnl: Profit/Loss amount
            initial_capital: Initial capital invested

        Returns:
            Percentage return as Decimal
        """
        try:
            pnl_dec = Decimal(str(pnl))
            capital_dec = Decimal(str(initial_capital))

            if capital_dec == 0:
                return Decimal('0')

            percentage = (pnl_dec / capital_dec) * Decimal('100')
            return percentage.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        except Exception as e:
            logger.error("Percentage return calculation failed", error=str(e))
            return Decimal('0')