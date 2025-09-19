"""
Analytics dashboard handlers for Telegram bot UI-backend integration.
"""

from typing import Optional, Dict, Any
from aiogram import types, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.utils.keyboard import InlineKeyboardBuilder
import structlog

from ...analytics import PnLCalculator, PerformanceAnalyzer, TradeAggregator
from ..core.decorators import require_api_keys
from .navigation_handler import NavigationHandler

logger = structlog.get_logger()


class AnalyticsCallback(CallbackData):
    __prefix__ = "analytics"
    action: str
    period: Optional[str] = None
    page: Optional[int] = None


class AnalyticsHandlers:
    """Handlers for analytics dashboard with real data integration."""

    def __init__(self, db_manager, hyperliquid_client=None):
        self.db = db_manager
        self.client = hyperliquid_client
        self.pnl_calculator = PnLCalculator(db_manager)
        self.performance_analyzer = PerformanceAnalyzer(db_manager)
        self.trade_aggregator = TradeAggregator(db_manager)
        self.navigation_handler = NavigationHandler(db_manager)

        # Setup router
        self.router = Router()
        self._setup_handlers()

    def get_router(self) -> Router:
        """Get the router with all analytics handlers."""
        return self.router

    def _setup_handlers(self):
        """Setup analytics callback handlers."""

        @self.router.callback_query(AnalyticsCallback.filter())
        async def handle_analytics_callback(
            callback: types.CallbackQuery, callback_data: AnalyticsCallback
        ):
            try:
                if callback_data.action == "menu":
                    await self.handle_analytics_menu(callback)
                elif callback_data.action == "portfolio":
                    await self.handle_portfolio_analytics(callback, callback_data)
                elif callback_data.action == "performance":
                    await self.handle_performance_analytics(callback, callback_data)
                elif callback_data.action == "history":
                    await self.handle_trade_history(callback, callback_data)
                elif callback_data.action == "risk":
                    await self.handle_risk_analytics(callback)
                else:
                    await callback.answer("Feature not yet implemented")

            except Exception as e:
                logger.error(
                    "Analytics callback failed",
                    action=callback_data.action,
                    user_id=callback.from_user.id,
                    error=str(e),
                )
                await callback.answer("❌ Error processing request")

    @require_api_keys(context_name="analytics")
    async def handle_analytics_menu(self, callback: types.CallbackQuery):
        """Show main analytics dashboard menu."""
        try:
            telegram_id = callback.from_user.id

            # Get quick overview data
            overview = await self._get_analytics_overview(telegram_id)

            # Add breadcrumb navigation
            breadcrumb = self.navigation_handler.create_breadcrumb_text("analytics")
            text = f"🧭 {breadcrumb}\n\n📊 <b>Analytics Dashboard</b>\n\n"
            text += "📈 <b>Portfolio Overview</b>\n"
            text += f"💰 Total P&L: {overview['total_pnl']}\n"
            text += f"📊 Unrealized: {overview['unrealized_pnl']}\n"
            text += f"💵 Realized: {overview['realized_pnl']}\n"
            text += f"📍 Active Positions: {overview['active_positions']}\n"
            text += f"📈 Win Rate: {overview['win_rate']}%\n\n"
            text += "Select analytics category:"

            keyboard = InlineKeyboardBuilder()
            keyboard.add(
                types.InlineKeyboardButton(
                    text="📊 Portfolio P&L",
                    callback_data=AnalyticsCallback(action="portfolio").pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="📈 Performance Metrics",
                    callback_data=AnalyticsCallback(action="performance").pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="📋 Trade History",
                    callback_data=AnalyticsCallback(action="history").pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="⚖️ Risk Analysis",
                    callback_data=AnalyticsCallback(action="risk").pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(text="← Main Menu", callback_data="hub_main")
            )
            keyboard.adjust(2, 2, 1)

            await callback.message.edit_text(
                text=text, reply_markup=keyboard.as_markup(), parse_mode="HTML"
            )

        except Exception as e:
            logger.error(
                "Analytics menu failed", telegram_id=callback.from_user.id, error=str(e)
            )
            await callback.answer("❌ Error loading analytics", show_alert=True)

    async def handle_portfolio_analytics(
        self, callback: types.CallbackQuery, callback_data: AnalyticsCallback
    ):
        """Show detailed portfolio P&L analytics."""
        try:
            telegram_id = callback.from_user.id
            period = callback_data.period or "30"

            # Get comprehensive portfolio data
            portfolio_data = await self.pnl_calculator.calculate_portfolio_pnl(
                telegram_id
            )

            # Get daily performance for the period
            daily_performance = await self.trade_aggregator.get_daily_performance(
                telegram_id, int(period)
            )

            # Add breadcrumb navigation
            breadcrumb = self.navigation_handler.create_breadcrumb_text(
                "analytics", "portfolio"
            )
            text = f"🧭 {breadcrumb}\n\n📊 <b>Portfolio P&L Analysis</b> ({period} days)\n\n"

            # Portfolio summary
            text += "💰 <b>Portfolio Summary</b>\n"
            text += f"💵 Total P&L: {self._format_pnl(portfolio_data['total_pnl'])}\n"
            text += f"📈 Unrealized: {self._format_pnl(portfolio_data['total_unrealized'])}\n"
            text += (
                f"💰 Realized: {self._format_pnl(portfolio_data['total_realized'])}\n"
            )
            text += f"📍 Positions: {portfolio_data['position_count']}\n\n"

            # Daily performance breakdown
            if daily_performance:
                text += "📅 <b>Daily Performance</b>\n"
                recent_days = daily_performance[-5:]  # Last 5 days
                for day in recent_days:
                    date_str = day["date"]
                    pnl_str = self._format_pnl(day["total_pnl"])
                    text += f"📊 {date_str}: {pnl_str}\n"
                text += "\n"

            # Portfolio composition if multiple positions
            if portfolio_data["position_count"] > 1:
                positions = await self.db.get_open_positions(telegram_id)
                text += "📈 <b>Position Breakdown</b>\n"
                for pos in positions[:5]:  # Top 5 positions
                    symbol = pos.get("symbol", "N/A")
                    pnl = self._format_pnl(pos.get("unrealized_pnl", "0"))
                    text += f"💎 {symbol}: {pnl}\n"
                if len(positions) > 5:
                    text += f"... and {len(positions) - 5} more\n"

            keyboard = InlineKeyboardBuilder()
            # Period selection buttons
            periods = [("7D", "7"), ("30D", "30"), ("90D", "90")]
            for label, days in periods:
                button_text = f"🔘 {label}" if days == period else label
                keyboard.add(
                    types.InlineKeyboardButton(
                        text=button_text,
                        callback_data=AnalyticsCallback(
                            action="portfolio", period=days
                        ).pack(),
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="📊 Export Data",
                    callback_data=AnalyticsCallback(action="export_portfolio").pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="← Analytics Menu",
                    callback_data=AnalyticsCallback(action="menu").pack(),
                )
            )
            keyboard.adjust(3, 1, 1)

            await callback.message.edit_text(
                text=text, reply_markup=keyboard.as_markup(), parse_mode="HTML"
            )

        except Exception as e:
            logger.error(
                "Portfolio analytics failed",
                telegram_id=callback.from_user.id,
                error=str(e),
            )
            await callback.answer("❌ Error loading portfolio data", show_alert=True)

    async def handle_performance_analytics(
        self, callback: types.CallbackQuery, callback_data: AnalyticsCallback
    ):
        """Show detailed performance metrics."""
        try:
            telegram_id = callback.from_user.id
            period = callback_data.period or "30"

            # Get performance metrics
            win_rate_data = await self.performance_analyzer.calculate_win_rate(
                telegram_id, int(period)
            )

            risk_metrics = (
                await self.performance_analyzer.calculate_risk_adjusted_returns(
                    telegram_id, int(period)
                )
            )

            consistency_data = (
                await self.performance_analyzer.calculate_consistency_metrics(
                    telegram_id, int(period)
                )
            )

            # Add breadcrumb navigation
            breadcrumb = self.navigation_handler.create_breadcrumb_text(
                "analytics", "performance"
            )
            text = (
                f"🧭 {breadcrumb}\n\n📈 <b>Performance Analysis</b> ({period} days)\n\n"
            )

            # Win rate metrics
            text += "🏆 <b>Win Rate Analysis</b>\n"
            text += f"✅ Win Rate: {win_rate_data['win_rate']}%\n"
            text += f"📊 Total Trades: {win_rate_data['total_trades']}\n"
            text += f"🎯 Winning Trades: {win_rate_data['winning_trades']}\n"
            text += f"📉 Losing Trades: {win_rate_data['losing_trades']}\n"
            text += f"⚖️ Profit Factor: {win_rate_data['profit_factor']}\n\n"

            # Risk-adjusted returns
            text += "⚖️ <b>Risk Analysis</b>\n"
            text += f"📈 Annual Return: {risk_metrics['annualized_return_pct']}%\n"
            text += f"📊 Volatility: {risk_metrics['annualized_volatility_pct']}%\n"
            text += f"⚡ Sharpe Ratio: {risk_metrics['sharpe_ratio']}\n"
            text += f"📉 Max Drawdown: {risk_metrics['max_drawdown_pct']}%\n\n"

            # Consistency metrics
            text += "🔄 <b>Consistency</b>\n"
            text += f"📅 Trading Days: {consistency_data['trading_days']}\n"
            text += f"📈 Profitable Days: {consistency_data['profitable_days']}\n"
            text += f"📉 Losing Days: {consistency_data['losing_days']}\n"
            text += f"🎯 Daily Win Rate: {consistency_data['daily_win_rate']}%\n"

            keyboard = InlineKeyboardBuilder()
            # Period selection
            periods = [("7D", "7"), ("30D", "30"), ("90D", "90")]
            for label, days in periods:
                button_text = f"🔘 {label}" if days == period else label
                keyboard.add(
                    types.InlineKeyboardButton(
                        text=button_text,
                        callback_data=AnalyticsCallback(
                            action="performance", period=days
                        ).pack(),
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="📊 Detailed Report",
                    callback_data=AnalyticsCallback(
                        action="detailed_performance"
                    ).pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="← Analytics Menu",
                    callback_data=AnalyticsCallback(action="menu").pack(),
                )
            )
            keyboard.adjust(3, 1, 1)

            await callback.message.edit_text(
                text=text, reply_markup=keyboard.as_markup(), parse_mode="HTML"
            )

        except Exception as e:
            logger.error(
                "Performance analytics failed",
                telegram_id=callback.from_user.id,
                error=str(e),
            )
            await callback.answer("❌ Error loading performance data", show_alert=True)

    async def handle_trade_history(
        self, callback: types.CallbackQuery, callback_data: AnalyticsCallback
    ):
        """Show trade history analytics."""
        try:
            telegram_id = callback.from_user.id
            page = callback_data.page or 0

            # Get trade summary
            trade_summary = await self.trade_aggregator.get_trade_summary(telegram_id)

            # Get symbol breakdown
            symbol_breakdown = await self.trade_aggregator.get_symbol_breakdown(
                telegram_id
            )

            # Get recent trades
            trades_per_page = 5
            offset = page * trades_per_page
            recent_trades = await self.db.get_trade_history(
                telegram_id, limit=trades_per_page, offset=offset
            )

            # Add breadcrumb navigation
            breadcrumb = self.navigation_handler.create_breadcrumb_text(
                "analytics", "history"
            )
            text = f"🧭 {breadcrumb}\n\n📋 <b>Trade History Analysis</b>\n\n"

            # Trade summary
            text += "📊 <b>Summary</b>\n"
            text += f"📈 Total Trades: {trade_summary['total_trades']}\n"
            text += f"💰 Total Volume: ${trade_summary['total_volume']}\n"
            text += f"📊 Avg Trade Size: ${trade_summary['avg_trade_size']}\n"
            text += f"💵 Total P&L: {self._format_pnl(trade_summary['total_pnl'])}\n\n"

            # Symbol breakdown (top 3)
            if symbol_breakdown:
                text += "💎 <b>Top Symbols</b>\n"
                for symbol_data in symbol_breakdown[:3]:
                    symbol = symbol_data["symbol"]
                    count = symbol_data["trade_count"]
                    pnl = self._format_pnl(symbol_data["total_pnl"])
                    text += f"📊 {symbol}: {count} trades, {pnl}\n"
                text += "\n"

            # Recent trades
            if recent_trades:
                text += f"📋 <b>Recent Trades</b> (Page {page + 1})\n"
                for trade in recent_trades:
                    symbol = trade.get("symbol", "N/A")
                    side = "Buy" if trade.get("side") == "B" else "Sell"
                    size = trade.get("size", "0")
                    price = trade.get("price", "0")
                    pnl = self._format_pnl(trade.get("pnl", "0"))
                    timestamp = trade.get("timestamp", "")
                    if timestamp:
                        date_str = timestamp[:10]  # YYYY-MM-DD
                    else:
                        date_str = "N/A"

                    text += f"📊 {symbol} {side} {size} @ ${price}\n"
                    text += f"   📅 {date_str} | P&L: {pnl}\n"
            else:
                text += "📋 <b>No trades found</b>\n"

            keyboard = InlineKeyboardBuilder()

            # Pagination
            if recent_trades and len(recent_trades) == trades_per_page:
                keyboard.add(
                    types.InlineKeyboardButton(
                        text="⬅️ Previous",
                        callback_data=AnalyticsCallback(
                            action="history", page=max(0, page - 1)
                        ).pack(),
                    )
                )
                keyboard.add(
                    types.InlineKeyboardButton(
                        text="➡️ Next",
                        callback_data=AnalyticsCallback(
                            action="history", page=page + 1
                        ).pack(),
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="📊 Export History",
                    callback_data=AnalyticsCallback(action="export_history").pack(),
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="← Analytics Menu",
                    callback_data=AnalyticsCallback(action="menu").pack(),
                )
            )
            keyboard.adjust(2, 1, 1)

            await callback.message.edit_text(
                text=text, reply_markup=keyboard.as_markup(), parse_mode="HTML"
            )

        except Exception as e:
            logger.error(
                "Trade history failed", telegram_id=callback.from_user.id, error=str(e)
            )
            await callback.answer("❌ Error loading trade history", show_alert=True)

    async def handle_risk_analytics(self, callback: types.CallbackQuery):
        """Show risk analysis and metrics."""
        try:
            telegram_id = callback.from_user.id

            # Get current positions for risk analysis
            positions = await self.db.get_open_positions(telegram_id)

            # Calculate portfolio metrics
            portfolio_data = await self.pnl_calculator.calculate_portfolio_pnl(
                telegram_id
            )

            # Get user settings for risk limits
            user_data = await self.db.get_user(telegram_id)

            # Add breadcrumb navigation
            breadcrumb = self.navigation_handler.create_breadcrumb_text(
                "analytics", "risk"
            )
            text = f"🧭 {breadcrumb}\n\n⚖️ <b>Risk Analysis</b>\n\n"

            # Portfolio risk overview
            text += "📊 <b>Portfolio Risk</b>\n"
            text += f"📍 Active Positions: {len(positions)}\n"
            text += f"💰 Total Exposure: {self._format_pnl(portfolio_data['total_unrealized'])}\n"

            if user_data:
                max_positions = user_data.get("max_positions", 5)
                text += f"🚫 Position Limit: {len(positions)}/{max_positions}\n"

            # Position concentration analysis
            if positions:
                text += "\n💎 <b>Position Concentration</b>\n"
                total_exposure = sum(
                    abs(float(pos.get("unrealized_pnl", 0))) for pos in positions
                )

                for pos in positions[:3]:  # Top 3 by exposure
                    symbol = pos.get("symbol", "N/A")
                    pnl = float(pos.get("unrealized_pnl", 0))
                    exposure_pct = (
                        (abs(pnl) / total_exposure * 100) if total_exposure > 0 else 0
                    )
                    risk_level = (
                        "🟢"
                        if exposure_pct < 30
                        else "🟡"
                        if exposure_pct < 50
                        else "🔴"
                    )
                    text += f"{risk_level} {symbol}: {exposure_pct:.1f}%\n"

            # Risk warnings
            text += "\n⚠️ <b>Risk Alerts</b>\n"
            risk_warnings = []

            if len(positions) > 3:
                risk_warnings.append("High position count - consider consolidation")

            if portfolio_data["position_count"] == 0:
                risk_warnings.append("No active positions")

            # Check for concentrated positions
            if positions:
                largest_position = max(
                    positions, key=lambda p: abs(float(p.get("unrealized_pnl", 0)))
                )
                largest_pnl = abs(float(largest_position.get("unrealized_pnl", 0)))
                if total_exposure > 0 and (largest_pnl / total_exposure) > 0.5:
                    risk_warnings.append(
                        f"High concentration in {largest_position.get('symbol', 'N/A')}"
                    )

            if risk_warnings:
                for warning in risk_warnings[:3]:  # Show max 3 warnings
                    text += f"⚠️ {warning}\n"
            else:
                text += "✅ No immediate risk concerns\n"

            keyboard = InlineKeyboardBuilder()
            keyboard.add(
                types.InlineKeyboardButton(
                    text="⚙️ Risk Settings", callback_data="settings_risk"
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="📊 Position Details", callback_data="status_positions"
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="← Analytics Menu",
                    callback_data=AnalyticsCallback(action="menu").pack(),
                )
            )
            keyboard.adjust(2, 1)

            await callback.message.edit_text(
                text=text, reply_markup=keyboard.as_markup(), parse_mode="HTML"
            )

        except Exception as e:
            logger.error(
                "Risk analytics failed", telegram_id=callback.from_user.id, error=str(e)
            )
            await callback.answer("❌ Error loading risk analysis", show_alert=True)

    async def _get_analytics_overview(self, telegram_id: int) -> Dict[str, Any]:
        """Get quick analytics overview for dashboard."""
        try:
            # Get portfolio P&L
            portfolio_data = await self.pnl_calculator.calculate_portfolio_pnl(
                telegram_id
            )

            # Get win rate for last 30 days
            win_rate_data = await self.performance_analyzer.calculate_win_rate(
                telegram_id, 30
            )

            return {
                "total_pnl": self._format_pnl(portfolio_data["total_pnl"]),
                "unrealized_pnl": self._format_pnl(portfolio_data["total_unrealized"]),
                "realized_pnl": self._format_pnl(portfolio_data["total_realized"]),
                "active_positions": portfolio_data["position_count"],
                "win_rate": win_rate_data["win_rate"],
            }

        except Exception as e:
            logger.error(
                "Analytics overview failed", telegram_id=telegram_id, error=str(e)
            )
            return {
                "total_pnl": "$0.00",
                "unrealized_pnl": "$0.00",
                "realized_pnl": "$0.00",
                "active_positions": 0,
                "win_rate": 0,
            }

    def _format_pnl(self, pnl_str: str) -> str:
        """Format P&L with appropriate color and sign."""
        try:
            pnl_value = float(pnl_str)
            if pnl_value > 0:
                return f"<b>+${pnl_value:.2f}</b> 📈"
            elif pnl_value < 0:
                return f"<b>${pnl_value:.2f}</b> 📉"
            else:
                return f"${pnl_value:.2f} ➡️"
        except (ValueError, TypeError):
            return "$0.00 ➡️"
