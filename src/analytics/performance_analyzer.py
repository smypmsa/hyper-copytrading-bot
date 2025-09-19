"""
Performance analysis engine for advanced trading metrics.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
import math
import structlog

logger = structlog.get_logger()


class PerformanceAnalyzer:
    """
    Advanced performance analysis for copy trading.

    Provides:
    - Win rate calculations
    - Average trade duration
    - Risk-adjusted returns (Sharpe ratio, etc.)
    - Drawdown analysis
    - Consistency metrics
    - Risk metrics
    """

    def __init__(self, db_manager):
        self.db = db_manager

    async def calculate_win_rate(
        self,
        telegram_id: int,
        days: int = 30,
        symbol: str = None
    ) -> Dict[str, Any]:
        """
        Calculate comprehensive win rate metrics.

        Args:
            telegram_id: User's telegram ID
            days: Analysis period in days
            symbol: Specific symbol (optional)

        Returns:
            Dictionary with win rate metrics
        """
        try:
            trades = await self.db.get_trade_history(telegram_id, limit=10000, symbol=symbol)
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            # Filter recent filled trades
            recent_trades = []
            for trade in trades:
                if (trade.get('status') == 'filled' and
                    trade.get('timestamp')):
                    try:
                        trade_time = datetime.fromisoformat(str(trade['timestamp']).replace('Z', '+00:00'))
                        if trade_time >= cutoff_date:
                            recent_trades.append(trade)
                    except Exception:
                        continue

            if not recent_trades:
                return self._empty_win_rate_metrics()

            # Categorize trades
            winning_trades = []
            losing_trades = []
            breakeven_trades = []

            for trade in recent_trades:
                pnl = Decimal(str(trade.get('pnl', '0')))
                if pnl > 0:
                    winning_trades.append(trade)
                elif pnl < 0:
                    losing_trades.append(trade)
                else:
                    breakeven_trades.append(trade)

            total_trades = len(recent_trades)
            win_count = len(winning_trades)
            loss_count = len(losing_trades)

            # Basic win rate
            win_rate = (win_count / total_trades * 100) if total_trades > 0 else 0

            # Profit factor (total wins / total losses)
            total_wins = sum(Decimal(str(t.get('pnl', '0'))) for t in winning_trades)
            total_losses = abs(sum(Decimal(str(t.get('pnl', '0'))) for t in losing_trades))
            profit_factor = float(total_wins / total_losses) if total_losses > 0 else float('inf') if total_wins > 0 else 0

            # Average win/loss amounts
            avg_win = total_wins / len(winning_trades) if winning_trades else Decimal('0')
            avg_loss = total_losses / len(losing_trades) if losing_trades else Decimal('0')

            # Expectancy (average expected return per trade)
            expectancy = (win_rate / 100 * float(avg_win)) - ((100 - win_rate) / 100 * float(avg_loss))

            return {
                'period_days': days,
                'symbol': symbol,
                'total_trades': total_trades,
                'winning_trades': win_count,
                'losing_trades': loss_count,
                'breakeven_trades': len(breakeven_trades),
                'win_rate': round(win_rate, 2),
                'loss_rate': round(loss_count / total_trades * 100, 2) if total_trades > 0 else 0,
                'total_wins': str(total_wins),
                'total_losses': str(total_losses),
                'avg_win': str(avg_win),
                'avg_loss': str(avg_loss),
                'profit_factor': round(profit_factor, 3),
                'expectancy': round(expectancy, 4)
            }

        except Exception as e:
            logger.error("Win rate calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return self._empty_win_rate_metrics()

    async def calculate_average_trade_duration(
        self,
        telegram_id: int,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Calculate average trade duration metrics.

        Note: This is a placeholder implementation since we don't currently track
        trade open/close times separately. In a full implementation, we would need
        to track when positions are opened and closed.

        Args:
            telegram_id: User's telegram ID
            days: Analysis period in days

        Returns:
            Dictionary with trade duration metrics
        """
        try:
            # Get recent trades
            trades = await self.db.get_trade_history(telegram_id, limit=1000)
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            recent_trades = []
            for trade in trades:
                if (trade.get('status') == 'filled' and
                    trade.get('timestamp')):
                    try:
                        trade_time = datetime.fromisoformat(str(trade['timestamp']).replace('Z', '+00:00'))
                        if trade_time >= cutoff_date:
                            recent_trades.append(trade)
                    except Exception:
                        continue

            if not recent_trades:
                return {
                    'period_days': days,
                    'total_trades': 0,
                    'avg_duration_minutes': 0,
                    'avg_duration_hours': 0,
                    'note': 'No trade duration data available - requires position open/close tracking'
                }

            # For now, return placeholder metrics
            # In full implementation, we would calculate actual duration between position open/close
            return {
                'period_days': days,
                'total_trades': len(recent_trades),
                'avg_duration_minutes': 0,  # Placeholder
                'avg_duration_hours': 0,    # Placeholder
                'note': 'Trade duration tracking to be implemented with position lifecycle tracking'
            }

        except Exception as e:
            logger.error("Trade duration calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return {
                'period_days': days,
                'total_trades': 0,
                'avg_duration_minutes': 0,
                'avg_duration_hours': 0,
                'error': str(e)
            }

    async def calculate_risk_adjusted_returns(
        self,
        telegram_id: int,
        days: int = 30,
        risk_free_rate: float = 0.02  # 2% annual risk-free rate
    ) -> Dict[str, Any]:
        """
        Calculate risk-adjusted return metrics including Sharpe ratio.

        Args:
            telegram_id: User's telegram ID
            days: Analysis period in days
            risk_free_rate: Annual risk-free rate for Sharpe calculation

        Returns:
            Dictionary with risk-adjusted metrics
        """
        try:
            # Get daily performance data
            daily_performance = await self._get_daily_returns(telegram_id, days)

            if len(daily_performance) < 2:
                return self._empty_risk_metrics()

            # Convert to daily returns
            daily_returns = [float(day['return_pct']) for day in daily_performance]

            # Calculate statistics
            total_return = sum(daily_returns)
            avg_daily_return = total_return / len(daily_returns)
            annualized_return = avg_daily_return * 252  # 252 trading days per year

            # Calculate volatility (standard deviation)
            variance = sum((r - avg_daily_return) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
            daily_volatility = math.sqrt(variance)
            annualized_volatility = daily_volatility * math.sqrt(252)

            # Sharpe ratio
            daily_risk_free = risk_free_rate / 252
            sharpe_ratio = (avg_daily_return - daily_risk_free) / daily_volatility if daily_volatility > 0 else 0

            # Maximum drawdown
            max_drawdown = self._calculate_max_drawdown(daily_performance)

            # Calmar ratio (annualized return / max drawdown)
            calmar_ratio = annualized_return / abs(max_drawdown) if max_drawdown != 0 else 0

            return {
                'period_days': days,
                'total_return_pct': round(total_return, 4),
                'annualized_return_pct': round(annualized_return * 100, 2),
                'annualized_volatility_pct': round(annualized_volatility * 100, 2),
                'sharpe_ratio': round(sharpe_ratio, 3),
                'max_drawdown_pct': round(max_drawdown * 100, 2),
                'calmar_ratio': round(calmar_ratio, 3),
                'daily_volatility': round(daily_volatility * 100, 4),
                'risk_free_rate': risk_free_rate,
                'trading_days': len(daily_performance)
            }

        except Exception as e:
            logger.error("Risk-adjusted returns calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return self._empty_risk_metrics()

    async def calculate_consistency_metrics(
        self,
        telegram_id: int,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Calculate trading consistency and reliability metrics.

        Args:
            telegram_id: User's telegram ID
            days: Analysis period in days

        Returns:
            Dictionary with consistency metrics
        """
        try:
            daily_performance = await self._get_daily_returns(telegram_id, days)

            if not daily_performance:
                return {
                    'period_days': days,
                    'profitable_days': 0,
                    'losing_days': 0,
                    'breakeven_days': 0,
                    'consistency_score': 0,
                    'profit_factor': 0
                }

            # Categorize days
            profitable_days = sum(1 for day in daily_performance if day['daily_pnl'] > 0)
            losing_days = sum(1 for day in daily_performance if day['daily_pnl'] < 0)
            breakeven_days = sum(1 for day in daily_performance if day['daily_pnl'] == 0)

            total_days = len(daily_performance)
            consistency_score = (profitable_days / total_days * 100) if total_days > 0 else 0

            # Calculate profit factor on daily basis
            total_profitable = sum(day['daily_pnl'] for day in daily_performance if day['daily_pnl'] > 0)
            total_losses = abs(sum(day['daily_pnl'] for day in daily_performance if day['daily_pnl'] < 0))
            daily_profit_factor = total_profitable / total_losses if total_losses > 0 else float('inf') if total_profitable > 0 else 0

            return {
                'period_days': days,
                'trading_days': total_days,
                'profitable_days': profitable_days,
                'losing_days': losing_days,
                'breakeven_days': breakeven_days,
                'daily_win_rate': round(consistency_score, 2),
                'daily_profit_factor': round(float(daily_profit_factor), 3) if daily_profit_factor != float('inf') else 999.99,
                'avg_daily_return': str(sum(day['daily_pnl'] for day in daily_performance) / total_days) if total_days > 0 else '0'
            }

        except Exception as e:
            logger.error("Consistency metrics calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return {
                'period_days': days,
                'profitable_days': 0,
                'losing_days': 0,
                'consistency_score': 0
            }

    async def _get_daily_returns(
        self,
        telegram_id: int,
        days: int
    ) -> List[Dict[str, Any]]:
        """Get daily returns for analysis."""
        try:
            # Get daily performance from trade aggregator
            from .trade_aggregator import TradeAggregator
            aggregator = TradeAggregator(self.db)
            daily_performance = await aggregator.get_daily_performance(telegram_id, days)

            # Convert to format needed for risk analysis
            daily_returns = []
            for day in daily_performance:
                daily_pnl = Decimal(day['total_pnl'])
                # For percentage return calculation, we'd need account balance
                # For now, use absolute returns
                daily_returns.append({
                    'date': day['date'],
                    'daily_pnl': float(daily_pnl),
                    'return_pct': float(daily_pnl) / 10000  # Placeholder: assuming 10k account
                })

            return daily_returns

        except Exception as e:
            logger.error("Daily returns calculation failed",
                        telegram_id=telegram_id,
                        error=str(e))
            return []

    def _calculate_max_drawdown(self, daily_performance: List[Dict[str, Any]]) -> float:
        """Calculate maximum drawdown from daily returns."""
        try:
            if not daily_performance:
                return 0.0

            # Calculate cumulative returns
            cumulative_return = 0
            peak = 0
            max_drawdown = 0

            for day in daily_performance:
                cumulative_return += day['return_pct']
                if cumulative_return > peak:
                    peak = cumulative_return
                drawdown = (peak - cumulative_return) / (1 + peak) if peak > 0 else 0
                max_drawdown = max(max_drawdown, drawdown)

            return max_drawdown

        except Exception:
            return 0.0

    def _empty_win_rate_metrics(self) -> Dict[str, Any]:
        """Return empty win rate metrics structure."""
        return {
            'total_trades': 0,
            'winning_trades': 0,
            'losing_trades': 0,
            'breakeven_trades': 0,
            'win_rate': 0,
            'loss_rate': 0,
            'total_wins': '0',
            'total_losses': '0',
            'avg_win': '0',
            'avg_loss': '0',
            'profit_factor': 0,
            'expectancy': 0
        }

    def _empty_risk_metrics(self) -> Dict[str, Any]:
        """Return empty risk metrics structure."""
        return {
            'total_return_pct': 0,
            'annualized_return_pct': 0,
            'annualized_volatility_pct': 0,
            'sharpe_ratio': 0,
            'max_drawdown_pct': 0,
            'calmar_ratio': 0,
            'trading_days': 0
        }