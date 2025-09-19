"""
Trade history aggregation and summary statistics engine.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import structlog

logger = structlog.get_logger()


class TradeAggregator:
    """
    Trade history aggregation and summary statistics engine.

    Provides:
    - Trade summary statistics
    - Performance metrics calculation
    - Historical data analysis
    - Symbol-based analysis
    - Time-based analysis
    """

    def __init__(self, db_manager):
        self.db = db_manager

    async def get_trade_summary(
        self,
        telegram_id: int,
        days: int = 30,
        symbol: str = None
    ) -> Dict[str, Any]:
        """
        Get comprehensive trade summary for a user.

        Args:
            telegram_id: User's telegram ID
            days: Number of days to analyze (default 30)
            symbol: Specific symbol to analyze (optional)

        Returns:
            Dictionary with comprehensive trade statistics
        """
        try:
            # Get trades within the specified period
            trades = await self.db.get_trade_history(telegram_id, limit=10000, symbol=symbol)

            cutoff_date = datetime.utcnow() - timedelta(days=days)
            filtered_trades = []

            for trade in trades:
                if trade.get('timestamp'):
                    try:
                        trade_time = datetime.fromisoformat(str(trade['timestamp']).replace('Z', '+00:00'))
                        if trade_time >= cutoff_date:
                            filtered_trades.append(trade)
                    except Exception:
                        continue

            if not filtered_trades:
                return self._empty_summary()

            # Calculate basic statistics
            total_trades = len(filtered_trades)
            filled_trades = [t for t in filtered_trades if t.get('status') == 'filled']
            failed_trades = [t for t in filtered_trades if t.get('status') in ['failed', 'cancelled']]

            # P&L statistics
            total_pnl = sum(Decimal(str(t.get('pnl', '0'))) for t in filled_trades)
            winning_trades = [t for t in filled_trades if Decimal(str(t.get('pnl', '0'))) > 0]
            losing_trades = [t for t in filled_trades if Decimal(str(t.get('pnl', '0'))) < 0]

            # Volume statistics
            total_volume = sum(
                Decimal(str(t.get('size', '0'))) * Decimal(str(t.get('price', '0')))
                for t in filled_trades
            )

            # Calculate fees
            total_fees = sum(Decimal(str(t.get('fees', '0'))) for t in filled_trades)

            # Win rate
            win_rate = (len(winning_trades) / len(filled_trades) * 100) if filled_trades else 0

            # Average trade metrics
            avg_pnl = total_pnl / len(filled_trades) if filled_trades else Decimal('0')
            avg_win = (sum(Decimal(str(t.get('pnl', '0'))) for t in winning_trades) /
                      len(winning_trades)) if winning_trades else Decimal('0')
            avg_loss = (sum(Decimal(str(t.get('pnl', '0'))) for t in losing_trades) /
                       len(losing_trades)) if losing_trades else Decimal('0')

            # Risk-reward ratio
            risk_reward_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else Decimal('0')

            # Best and worst trades
            best_trade_pnl = max((Decimal(str(t.get('pnl', '0'))) for t in filled_trades), default=Decimal('0'))
            worst_trade_pnl = min((Decimal(str(t.get('pnl', '0'))) for t in filled_trades), default=Decimal('0'))

            return {
                'period_days': days,
                'symbol': symbol,
                'total_trades': total_trades,
                'filled_trades': len(filled_trades),
                'failed_trades': len(failed_trades),
                'success_rate': round(len(filled_trades) / total_trades * 100, 2) if total_trades > 0 else 0,

                # P&L metrics
                'total_pnl': str(total_pnl),
                'avg_pnl_per_trade': str(avg_pnl),
                'best_trade': str(best_trade_pnl),
                'worst_trade': str(worst_trade_pnl),

                # Win/Loss metrics
                'winning_trades': len(winning_trades),
                'losing_trades': len(losing_trades),
                'win_rate': round(win_rate, 2),
                'avg_win': str(avg_win),
                'avg_loss': str(avg_loss),
                'risk_reward_ratio': str(risk_reward_ratio),

                # Volume and fees
                'total_volume': str(total_volume),
                'total_fees': str(total_fees),
                'avg_trade_size': str(total_volume / len(filled_trades)) if filled_trades else '0',

                # Time period
                'start_date': cutoff_date.isoformat(),
                'end_date': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error("Trade summary calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return self._empty_summary()

    async def get_symbol_breakdown(
        self,
        telegram_id: int,
        days: int = 30
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get trade performance breakdown by symbol.

        Args:
            telegram_id: User's telegram ID
            days: Number of days to analyze

        Returns:
            Dictionary with per-symbol statistics
        """
        try:
            trades = await self.db.get_trade_history(telegram_id, limit=10000)
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            # Group trades by symbol
            symbol_trades = defaultdict(list)

            for trade in trades:
                if trade.get('timestamp') and trade.get('symbol'):
                    try:
                        trade_time = datetime.fromisoformat(str(trade['timestamp']).replace('Z', '+00:00'))
                        if trade_time >= cutoff_date:
                            symbol_trades[trade['symbol']].append(trade)
                    except Exception:
                        continue

            symbol_stats = {}

            for symbol, trades in symbol_trades.items():
                filled_trades = [t for t in trades if t.get('status') == 'filled']

                if filled_trades:
                    total_pnl = sum(Decimal(str(t.get('pnl', '0'))) for t in filled_trades)
                    winning_trades = sum(1 for t in filled_trades if Decimal(str(t.get('pnl', '0'))) > 0)
                    total_volume = sum(
                        Decimal(str(t.get('size', '0'))) * Decimal(str(t.get('price', '0')))
                        for t in filled_trades
                    )

                    symbol_stats[symbol] = {
                        'trade_count': len(filled_trades),
                        'total_pnl': str(total_pnl),
                        'win_rate': round(winning_trades / len(filled_trades) * 100, 2),
                        'total_volume': str(total_volume),
                        'avg_pnl': str(total_pnl / len(filled_trades))
                    }

            return symbol_stats

        except Exception as e:
            logger.error("Symbol breakdown calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return {}

    async def get_daily_performance(
        self,
        telegram_id: int,
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Get daily performance breakdown.

        Args:
            telegram_id: User's telegram ID
            days: Number of days to analyze

        Returns:
            List of daily performance records
        """
        try:
            trades = await self.db.get_trade_history(telegram_id, limit=10000)
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            # Group trades by date
            daily_trades = defaultdict(list)

            for trade in trades:
                if trade.get('timestamp'):
                    try:
                        trade_time = datetime.fromisoformat(str(trade['timestamp']).replace('Z', '+00:00'))
                        if trade_time >= cutoff_date:
                            trade_date = trade_time.date()
                            daily_trades[trade_date].append(trade)
                    except Exception:
                        continue

            daily_performance = []

            for date in sorted(daily_trades.keys()):
                trades_for_date = daily_trades[date]
                filled_trades = [t for t in trades_for_date if t.get('status') == 'filled']

                if filled_trades:
                    daily_pnl = sum(Decimal(str(t.get('pnl', '0'))) for t in filled_trades)
                    daily_volume = sum(
                        Decimal(str(t.get('size', '0'))) * Decimal(str(t.get('price', '0')))
                        for t in filled_trades
                    )
                    winning_trades = sum(1 for t in filled_trades if Decimal(str(t.get('pnl', '0'))) > 0)

                    daily_performance.append({
                        'date': date.isoformat(),
                        'trade_count': len(filled_trades),
                        'total_pnl': str(daily_pnl),
                        'total_volume': str(daily_volume),
                        'win_rate': round(winning_trades / len(filled_trades) * 100, 2) if filled_trades else 0,
                        'avg_pnl': str(daily_pnl / len(filled_trades))
                    })

            return daily_performance

        except Exception as e:
            logger.error("Daily performance calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return []

    async def get_leader_comparison(
        self,
        telegram_id: int,
        leader_address: str,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Compare follower performance with specific leader.

        Args:
            telegram_id: User's telegram ID
            leader_address: Leader's address to compare with
            days: Number of days to analyze

        Returns:
            Dictionary with comparison metrics
        """
        try:
            # Get follower trades for this leader
            trades = await self.db.get_trade_history(telegram_id, limit=10000)
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            leader_trades = []
            for trade in trades:
                if (trade.get('leader_address') == leader_address and
                    trade.get('timestamp')):
                    try:
                        trade_time = datetime.fromisoformat(str(trade['timestamp']).replace('Z', '+00:00'))
                        if trade_time >= cutoff_date:
                            leader_trades.append(trade)
                    except Exception:
                        continue

            if not leader_trades:
                return {
                    'leader_address': leader_address,
                    'follower_trades': 0,
                    'follower_pnl': '0',
                    'comparison_available': False
                }

            filled_trades = [t for t in leader_trades if t.get('status') == 'filled']
            total_pnl = sum(Decimal(str(t.get('pnl', '0'))) for t in filled_trades)
            winning_trades = sum(1 for t in filled_trades if Decimal(str(t.get('pnl', '0'))) > 0)

            return {
                'leader_address': leader_address,
                'follower_trades': len(filled_trades),
                'follower_pnl': str(total_pnl),
                'follower_win_rate': round(winning_trades / len(filled_trades) * 100, 2) if filled_trades else 0,
                'avg_trade_pnl': str(total_pnl / len(filled_trades)) if filled_trades else '0',
                'comparison_available': True
            }

        except Exception as e:
            logger.error("Leader comparison calculation failed",
                        telegram_id=telegram_id,
                        leader_address=leader_address,
                        error=str(e))
            return {
                'leader_address': leader_address,
                'follower_trades': 0,
                'follower_pnl': '0',
                'comparison_available': False
            }

    def _empty_summary(self) -> Dict[str, Any]:
        """Return empty summary structure."""
        return {
            'total_trades': 0,
            'filled_trades': 0,
            'failed_trades': 0,
            'success_rate': 0,
            'total_pnl': '0',
            'avg_pnl_per_trade': '0',
            'best_trade': '0',
            'worst_trade': '0',
            'winning_trades': 0,
            'losing_trades': 0,
            'win_rate': 0,
            'avg_win': '0',
            'avg_loss': '0',
            'risk_reward_ratio': '0',
            'total_volume': '0',
            'total_fees': '0',
            'avg_trade_size': '0'
        }