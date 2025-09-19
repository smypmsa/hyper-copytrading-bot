"""
Telegram handlers for production monitoring dashboard
"""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from ...database.manager import DatabaseManager
from ...monitoring.dashboard_manager import DashboardManager
from ...utils.logging import get_logger
from ..ui.keyboards import ButtonStyle
from ..ui.text_constants import UIText

logger = get_logger(__name__)


class MonitoringHandlers:
    """Telegram handlers for monitoring dashboard"""

    def __init__(self, database_manager: DatabaseManager) -> None:
        self.db = database_manager
        self.dashboard_manager = DashboardManager(database_manager)
        self.router = Router()
        self._setup_handlers()

    def _setup_handlers(self) -> None:
        """Setup all monitoring-related handlers"""
        # Admin monitoring commands
        self.router.message(Command("monitor"))(self.handle_monitor_command)
        self.router.message(Command("health"))(self.handle_health_command)
        self.router.message(Command("alerts"))(self.handle_alerts_command)
        self.router.message(Command("metrics"))(self.handle_metrics_command)

        # Monitoring callback handlers
        self.router.callback_query(F.data.startswith("monitor_"))(
            self.handle_monitor_callback
        )
        self.router.callback_query(F.data.startswith("dashboard_"))(
            self.handle_dashboard_callback
        )
        self.router.callback_query(F.data.startswith("alerts_"))(
            self.handle_alerts_callback
        )

    def get_router(self) -> Router:
        """Get the router with all monitoring handlers"""
        return self.router

    async def handle_monitor_command(self, message: Message) -> None:
        """Handle /monitor command - main monitoring dashboard"""
        try:
            # Check if user is admin
            if not await self._is_admin_user(message.from_user.id):
                await message.answer("❌ Access denied. Admin privileges required.")
                return

            # Get dashboard overview
            dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
            alert_status = await self.dashboard_manager.get_alert_status()

            # Format overview message
            overview_msg = await self._format_dashboard_overview(
                dashboard_data, alert_status
            )

            # Create monitoring keyboard
            keyboard = self._create_monitor_keyboard()

            await message.answer(overview_msg, reply_markup=keyboard, parse_mode="HTML")

        except Exception as e:
            logger.error(
                "Failed to handle monitor command",
                error=str(e),
                user_id=message.from_user.id,
            )
            await message.answer(
                "❌ Failed to load monitoring dashboard. Please try again."
            )

    async def handle_health_command(self, message: Message) -> None:
        """Handle /health command - system health check"""
        try:
            # Check if user is admin
            if not await self._is_admin_user(message.from_user.id):
                await message.answer("❌ Access denied. Admin privileges required.")
                return

            # Get health status
            dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
            health_msg = await self._format_health_status(dashboard_data.system_health)

            await message.answer(health_msg, parse_mode="HTML")

        except Exception as e:
            logger.error(
                "Failed to handle health command",
                error=str(e),
                user_id=message.from_user.id,
            )
            await message.answer("❌ Failed to check system health. Please try again.")

    async def handle_alerts_command(self, message: Message) -> None:
        """Handle /alerts command - show current alerts"""
        try:
            # Check if user is admin
            if not await self._is_admin_user(message.from_user.id):
                await message.answer("❌ Access denied. Admin privileges required.")
                return

            # Get alert status
            alert_status = await self.dashboard_manager.get_alert_status()
            alerts_msg = await self._format_alerts_status(alert_status)

            # Create alerts keyboard
            keyboard = self._create_alerts_keyboard()

            await message.answer(alerts_msg, reply_markup=keyboard, parse_mode="HTML")

        except Exception as e:
            logger.error(
                "Failed to handle alerts command",
                error=str(e),
                user_id=message.from_user.id,
            )
            await message.answer("❌ Failed to load alerts. Please try again.")

    async def handle_metrics_command(self, message: Message) -> None:
        """Handle /metrics command - detailed metrics"""
        try:
            # Check if user is admin
            if not await self._is_admin_user(message.from_user.id):
                await message.answer("❌ Access denied. Admin privileges required.")
                return

            # Get metrics overview
            dashboard_data = await self.dashboard_manager.get_dashboard_data("24h")
            metrics_msg = await self._format_metrics_overview(dashboard_data)

            # Create metrics keyboard
            keyboard = self._create_metrics_keyboard()

            await message.answer(metrics_msg, reply_markup=keyboard, parse_mode="HTML")

        except Exception as e:
            logger.error(
                "Failed to handle metrics command",
                error=str(e),
                user_id=message.from_user.id,
            )
            await message.answer("❌ Failed to load metrics. Please try again.")

    async def handle_monitor_callback(self, callback_query: CallbackQuery) -> None:
        """Handle monitoring-related callbacks"""
        try:
            data = callback_query.data
            action = data.replace("monitor_", "")

            if action == "refresh":
                await self._handle_refresh_dashboard(callback_query)
            elif action == "system":
                await self._handle_system_details(callback_query)
            elif action == "trading":
                await self._handle_trading_details(callback_query)
            elif action == "errors":
                await self._handle_error_details(callback_query)
            elif action == "users":
                await self._handle_user_details(callback_query)
            elif action == "financial":
                await self._handle_financial_details(callback_query)
            else:
                await callback_query.answer("❌ Unknown action", show_alert=True)

        except Exception as e:
            logger.error(
                "Failed to handle monitor callback",
                error=str(e),
                callback_data=callback_query.data,
            )
            await callback_query.answer("❌ Failed to process request", show_alert=True)

    async def handle_dashboard_callback(self, callback_query: CallbackQuery) -> None:
        """Handle dashboard-related callbacks"""
        try:
            data = callback_query.data
            action = data.replace("dashboard_", "")

            if action.startswith("timerange_"):
                time_range = action.replace("timerange_", "")
                await self._handle_timerange_change(callback_query, time_range)
            elif action == "back":
                await self._handle_back_to_overview(callback_query)
            else:
                await callback_query.answer("❌ Unknown action", show_alert=True)

        except Exception as e:
            logger.error(
                "Failed to handle dashboard callback",
                error=str(e),
                callback_data=callback_query.data,
            )
            await callback_query.answer("❌ Failed to process request", show_alert=True)

    async def handle_alerts_callback(self, callback_query: CallbackQuery) -> None:
        """Handle alerts-related callbacks"""
        try:
            data = callback_query.data
            action = data.replace("alerts_", "")

            if action == "acknowledge":
                await self._handle_acknowledge_alerts(callback_query)
            elif action == "details":
                await self._handle_alert_details(callback_query)
            elif action == "refresh":
                await self._handle_refresh_alerts(callback_query)
            else:
                await callback_query.answer("❌ Unknown action", show_alert=True)

        except Exception as e:
            logger.error(
                "Failed to handle alerts callback",
                error=str(e),
                callback_data=callback_query.data,
            )
            await callback_query.answer("❌ Failed to process request", show_alert=True)

    async def _format_dashboard_overview(self, dashboard_data, alert_status) -> str:
        """Format dashboard overview message"""
        status_emoji = {
            "healthy": ButtonStyle.STATUS_ACTIVE.value,
            "warning": ButtonStyle.STATUS_PAUSED.value,
            "critical": ButtonStyle.STATUS_INACTIVE.value,
            "unknown": ButtonStyle.SECONDARY.value,
        }

        system_status = dashboard_data.system_health.get("database", {}).get(
            "status", "unknown"
        )
        trading_success = dashboard_data.trading_performance.get(
            "order_execution", {}
        ).get("success_rate", 0.0)
        error_rate = dashboard_data.error_rates.get("overall", {}).get(
            "error_rate", 0.0
        )
        active_users = dashboard_data.user_engagement.get("active_users", {}).get(
            "total_active", 0
        )

        msg = f"""
🔍 <b>Production Monitoring Dashboard</b>

{status_emoji.get(alert_status["status"], "⚪")} <b>Overall Status:</b> {alert_status["status"].title()}
📊 <b>Last Updated:</b> {dashboard_data.timestamp.strftime("%H:%M:%S UTC")}

<b>📈 Key Metrics (1h):</b>
• System Health: {status_emoji.get(system_status, "⚪")} {system_status.title()}
• Trading Success: {trading_success:.1%}
• Error Rate: {error_rate:.2%}
• Active Users: {active_users}
• Active Alerts: {alert_status["alert_count"]}

<b>💰 Financial Summary:</b>
• Total P&L: {dashboard_data.financial_summary.get("profit_and_loss", {}).get("total_pnl", "0")} USD
• Trading Volume: {dashboard_data.financial_summary.get("trading_volume", {}).get("total_volume", "0")} USD
• Win Rate: {dashboard_data.financial_summary.get("profit_and_loss", {}).get("win_rate", 0.0):.1%}

Select a category below for detailed metrics:
        """

        return msg.strip()

    async def _format_health_status(self, system_health) -> str:
        """Format system health status message"""
        db_status = system_health.get("database", {})
        api_status = system_health.get("api", {})
        ws_status = system_health.get("websocket", {})
        perf_status = system_health.get("performance", {})

        msg = f"""
🏥 <b>System Health Status</b>

<b>💾 Database:</b>
• Status: {db_status.get("status", "unknown").title()}
• Latency: {db_status.get("latency_ms", 0):.1f}ms
• Active Connections: {db_status.get("connections_active", 0)}

<b>🌐 API Health:</b>
• Hyperliquid: {api_status.get("hyperliquid_status", "unknown").title()}
• Response Time: {api_status.get("response_time_ms", 0):.1f}ms
• Success Rate: {api_status.get("success_rate", 0.0):.1%}

<b>🔌 WebSocket:</b>
• Status: {ws_status.get("status", "unknown").title()}
• Active Connections: {ws_status.get("connections_active", 0)}
• Reconnect Count: {ws_status.get("reconnect_count", 0)}

<b>⚡ Performance:</b>
• Memory Usage: {perf_status.get("memory_usage_percent", 0):.1f}%
• CPU Usage: {perf_status.get("cpu_usage_percent", 0):.1f}%
• Disk Usage: {perf_status.get("disk_usage_percent", 0):.1f}%
        """

        return msg.strip()

    async def _format_alerts_status(self, alert_status) -> str:
        """Format alerts status message"""
        if alert_status["alert_count"] == 0:
            return "✅ <b>No Active Alerts</b>\n\nAll systems are operating normally."

        status_emoji = {"critical": "🔴", "warning": "🟡", "info": "🔵"}

        msg = f"""
🚨 <b>Active Alerts ({alert_status["alert_count"]})</b>

<b>Overall Status:</b> {alert_status["status"].title()}
<b>Last Check:</b> {alert_status["last_check"]}

<b>Active Alerts:</b>
        """

        for alert in alert_status["alerts"][:10]:  # Show up to 10 alerts
            emoji = status_emoji.get(alert["type"], "⚪")
            msg += f"\n{emoji} <b>{alert['category'].title()}:</b> {alert['message']}"

        if len(alert_status["alerts"]) > 10:
            msg += f"\n\n... and {len(alert_status['alerts']) - 10} more alerts"

        return msg.strip()

    async def _format_metrics_overview(self, dashboard_data) -> str:
        """Format metrics overview message"""
        trading = dashboard_data.trading_performance.get("order_execution", {})
        errors = dashboard_data.error_rates.get("overall", {})
        users = dashboard_data.user_engagement.get("active_users", {})
        financial = dashboard_data.financial_summary.get("profit_and_loss", {})

        msg = f"""
📊 <b>Metrics Overview (24h)</b>

<b>🎯 Trading Performance:</b>
• Total Orders: {trading.get("total_orders", 0):,}
• Success Rate: {trading.get("success_rate", 0.0):.2%}
• Avg Latency: {trading.get("average_latency_ms", 0):.1f}ms
• Failed Orders: {trading.get("failed_orders", 0):,}

<b>❗ Error Rates:</b>
• Overall Error Rate: {errors.get("error_rate", 0.0):.3%}
• Total Errors: {errors.get("total_errors", 0):,}
• Total Requests: {errors.get("total_requests", 0):,}

<b>👥 User Engagement:</b>
• Active Users: {users.get("total_active", 0):,}
• New Users: {users.get("new_users", 0):,}
• Growth Rate: {users.get("growth_rate", 0.0):.1%}

<b>💰 Financial Performance:</b>
• Total P&L: {financial.get("total_pnl", "0")} USD
• Win Rate: {financial.get("win_rate", 0.0):.1%}
• Winning Trades: {financial.get("winning_trades", 0):,}
• Losing Trades: {financial.get("losing_trades", 0):,}
        """

        return msg.strip()

    def _create_monitor_keyboard(self) -> InlineKeyboardMarkup:
        """Create monitoring dashboard keyboard"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🖥️ System", callback_data="monitor_system"
                    ),
                    InlineKeyboardButton(
                        text="📈 Trading", callback_data="monitor_trading"
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text="❗ Errors", callback_data="monitor_errors"
                    ),
                    InlineKeyboardButton(
                        text="👥 Users", callback_data="monitor_users"
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text="💰 Financial", callback_data="monitor_financial"
                    ),
                    InlineKeyboardButton(
                        text="🔄 Refresh", callback_data="monitor_refresh"
                    ),
                ],
            ]
        )
        return keyboard

    def _create_alerts_keyboard(self) -> InlineKeyboardMarkup:
        """Create alerts management keyboard"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Acknowledge", callback_data="alerts_acknowledge"
                    ),
                    InlineKeyboardButton(
                        text="📋 Details", callback_data="alerts_details"
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text="🔄 Refresh", callback_data="alerts_refresh"
                    ),
                    InlineKeyboardButton(text="← Back", callback_data="dashboard_back"),
                ],
            ]
        )
        return keyboard

    def _create_metrics_keyboard(self) -> InlineKeyboardMarkup:
        """Create metrics keyboard"""
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="1h", callback_data="dashboard_timerange_1h"
                    ),
                    InlineKeyboardButton(
                        text="24h", callback_data="dashboard_timerange_24h"
                    ),
                    InlineKeyboardButton(
                        text="7d", callback_data="dashboard_timerange_7d"
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text="🔄 Refresh", callback_data="monitor_refresh"
                    ),
                    InlineKeyboardButton(text="← Back", callback_data="dashboard_back"),
                ],
            ]
        )
        return keyboard

    async def _handle_refresh_dashboard(self, callback_query: CallbackQuery) -> None:
        """Handle dashboard refresh"""
        await callback_query.answer("Refreshing dashboard...")

        # Get fresh data
        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        alert_status = await self.dashboard_manager.get_alert_status()

        # Update message
        overview_msg = await self._format_dashboard_overview(
            dashboard_data, alert_status
        )
        keyboard = self._create_monitor_keyboard()

        await callback_query.message.edit_text(
            overview_msg, reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_system_details(self, callback_query: CallbackQuery) -> None:
        """Handle system details view"""
        await callback_query.answer("Loading system details...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        health_msg = await self._format_health_status(dashboard_data.system_health)

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back", callback_data="dashboard_back")]
            ]
        )

        await callback_query.message.edit_text(
            health_msg, reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_trading_details(self, callback_query: CallbackQuery) -> None:
        """Handle trading details view"""
        await callback_query.answer("Loading trading details...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        trading = dashboard_data.trading_performance

        msg = f"""
📈 <b>Trading Performance Details</b>

<b>🎯 Order Execution:</b>
• Total Orders: {trading.get("order_execution", {}).get("total_orders", 0):,}
• Success Rate: {trading.get("order_execution", {}).get("success_rate", 0.0):.2%}
• Avg Latency: {trading.get("order_execution", {}).get("average_latency_ms", 0):.1f}ms
• Failed Orders: {trading.get("order_execution", {}).get("failed_orders", 0):,}
• Pending Orders: {trading.get("order_execution", {}).get("pending_orders", 0):,}

<b>📊 Position Tracking:</b>
• Accuracy Rate: {trading.get("position_tracking", {}).get("accuracy_rate", 0.0):.2%}
• Sync Errors: {trading.get("position_tracking", {}).get("sync_errors", 0):,}
• Positions Tracked: {trading.get("position_tracking", {}).get("positions_tracked", 0):,}

<b>🛡️ Risk Management:</b>
• Violations Prevented: {trading.get("risk_management", {}).get("violations_prevented", 0):,}
• Checks Passed: {trading.get("risk_management", {}).get("risk_checks_passed", 0):,}
• Check Success Rate: {trading.get("risk_management", {}).get("risk_check_rate", 0.0):.2%}

<b>👥 Copy Trading:</b>
• Active Followers: {trading.get("copy_trading", {}).get("active_followers", 0):,}
• Copy Success Rate: {trading.get("copy_trading", {}).get("copy_success_rate", 0.0):.2%}
• Copied Trades: {trading.get("copy_trading", {}).get("total_copied_trades", 0):,}
• Copy Latency: {trading.get("copy_trading", {}).get("copy_latency_ms", 0):.1f}ms
        """

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back", callback_data="dashboard_back")]
            ]
        )

        await callback_query.message.edit_text(
            msg.strip(), reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_error_details(self, callback_query: CallbackQuery) -> None:
        """Handle error details view"""
        await callback_query.answer("Loading error details...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        errors = dashboard_data.error_rates

        msg = f"""
❗ <b>Error Rate Details</b>

<b>📊 Overall:</b>
• Error Rate: {errors.get("overall", {}).get("error_rate", 0.0):.3%}
• Total Errors: {errors.get("overall", {}).get("total_errors", 0):,}
• Total Requests: {errors.get("overall", {}).get("total_requests", 0):,}

<b>🌐 API Errors:</b>
• Rate: {errors.get("api_errors", {}).get("rate", 0.0):.3%}
• Count: {errors.get("api_errors", {}).get("count", 0):,}
• Rate Limit Errors: {errors.get("api_errors", {}).get("rate_limit_errors", 0):,}
• Connection Errors: {errors.get("api_errors", {}).get("connection_errors", 0):,}

<b>📈 Trading Errors:</b>
• Rate: {errors.get("trading_errors", {}).get("rate", 0.0):.3%}
• Count: {errors.get("trading_errors", {}).get("count", 0):,}
• Order Failures: {errors.get("trading_errors", {}).get("order_failures", 0):,}
• Sync Errors: {errors.get("trading_errors", {}).get("position_sync_errors", 0):,}

<b>🖥️ System Errors:</b>
• Rate: {errors.get("system_errors", {}).get("rate", 0.0):.3%}
• Count: {errors.get("system_errors", {}).get("count", 0):,}
• Memory Errors: {errors.get("system_errors", {}).get("memory_errors", 0):,}
• Timeout Errors: {errors.get("system_errors", {}).get("timeout_errors", 0):,}
        """

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back", callback_data="dashboard_back")]
            ]
        )

        await callback_query.message.edit_text(
            msg.strip(), reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_user_details(self, callback_query: CallbackQuery) -> None:
        """Handle user details view"""
        await callback_query.answer("Loading user details...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        users = dashboard_data.user_engagement

        msg = f"""
👥 <b>User Engagement Details</b>

<b>👤 Active Users:</b>
• Total Active: {users.get("active_users", {}).get("total_active", 0):,}
• New Users: {users.get("active_users", {}).get("new_users", 0):,}
• Returning Users: {users.get("active_users", {}).get("returning_users", 0):,}
• Growth Rate: {users.get("active_users", {}).get("user_growth_rate", 0.0):.1%}

<b>⌨️ Command Usage:</b>
• Total Commands: {users.get("command_usage", {}).get("total_commands", 0):,}
• Unique Users: {users.get("command_usage", {}).get("unique_users", 0):,}
• Commands/User: {users.get("command_usage", {}).get("commands_per_user", 0.0):.1f}

<b>🔥 Sessions:</b>
• Total Sessions: {users.get("sessions", {}).get("total_sessions", 0):,}
• Avg Duration: {users.get("sessions", {}).get("average_duration_minutes", 0.0):.1f} min
• Bounce Rate: {users.get("sessions", {}).get("bounce_rate", 0.0):.1%}
• Peak Concurrent: {users.get("sessions", {}).get("peak_concurrent_users", 0):,}

<b>📈 Trading Activity:</b>
• Active Traders: {users.get("trading_activity", {}).get("active_traders", 0):,}
• Copy Trading Adoption: {users.get("trading_activity", {}).get("copy_trading_adoption", 0.0):.1%}
• Avg Positions/User: {users.get("trading_activity", {}).get("average_positions_per_user", 0.0):.1f}
• Retention Rate: {users.get("trading_activity", {}).get("user_retention_rate", 0.0):.1%}
        """

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back", callback_data="dashboard_back")]
            ]
        )

        await callback_query.message.edit_text(
            msg.strip(), reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_financial_details(self, callback_query: CallbackQuery) -> None:
        """Handle financial details view"""
        await callback_query.answer("Loading financial details...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        financial = dashboard_data.financial_summary

        msg = f"""
💰 <b>Financial Summary Details</b>

<b>📊 Profit & Loss:</b>
• Total P&L: {financial.get("profit_and_loss", {}).get("total_pnl", "0")} USD
• Realized P&L: {financial.get("profit_and_loss", {}).get("realized_pnl", "0")} USD
• Unrealized P&L: {financial.get("profit_and_loss", {}).get("unrealized_pnl", "0")} USD
• Win Rate: {financial.get("profit_and_loss", {}).get("win_rate", 0.0):.1%}
• Winning Trades: {financial.get("profit_and_loss", {}).get("winning_trades", 0):,}
• Losing Trades: {financial.get("profit_and_loss", {}).get("losing_trades", 0):,}

<b>📈 Trading Volume:</b>
• Total Volume: {financial.get("trading_volume", {}).get("total_volume", "0")} USD
• Daily Average: {financial.get("trading_volume", {}).get("daily_average", "0")} USD
• Volume Trend: {financial.get("trading_volume", {}).get("volume_trend", "stable").title()}

<b>💸 Fees & Costs:</b>
• Total Fees: {financial.get("fees_and_costs", {}).get("total_fees", "0")} USD
• Avg Fee/Trade: {financial.get("fees_and_costs", {}).get("average_fee_per_trade", "0")} USD
• Fee Rate: {financial.get("fees_and_costs", {}).get("fee_rate", 0.0):.4%}

<b>💼 Portfolio:</b>
• Portfolio Value: {financial.get("portfolio_metrics", {}).get("total_portfolio_value", "0")} USD
• Available Balance: {financial.get("portfolio_metrics", {}).get("available_balance", "0")} USD
• Margin Used: {financial.get("portfolio_metrics", {}).get("margin_used", "0")} USD
• Margin Utilization: {financial.get("portfolio_metrics", {}).get("margin_utilization", 0.0):.1%}
        """

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back", callback_data="dashboard_back")]
            ]
        )

        await callback_query.message.edit_text(
            msg.strip(), reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_timerange_change(
        self, callback_query: CallbackQuery, time_range: str
    ) -> None:
        """Handle time range change"""
        await callback_query.answer(f"Switching to {time_range} view...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data(time_range)
        metrics_msg = await self._format_metrics_overview(dashboard_data)
        keyboard = self._create_metrics_keyboard()

        await callback_query.message.edit_text(
            metrics_msg, reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_back_to_overview(self, callback_query: CallbackQuery) -> None:
        """Handle back to overview"""
        await callback_query.answer("Loading overview...")

        dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
        alert_status = await self.dashboard_manager.get_alert_status()
        overview_msg = await self._format_dashboard_overview(
            dashboard_data, alert_status
        )
        keyboard = self._create_monitor_keyboard()

        await callback_query.message.edit_text(
            overview_msg, reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_acknowledge_alerts(self, callback_query: CallbackQuery) -> None:
        """Handle acknowledge alerts"""
        await callback_query.answer("Alerts acknowledged", show_alert=True)
        # In a real implementation, this would mark alerts as acknowledged in the database

    async def _handle_alert_details(self, callback_query: CallbackQuery) -> None:
        """Handle alert details view"""
        await callback_query.answer("Loading alert details...")

        alert_status = await self.dashboard_manager.get_alert_status()

        if alert_status["alert_count"] == 0:
            msg = "✅ <b>No Active Alerts</b>\n\nAll systems are operating normally."
        else:
            msg = f"""
🚨 <b>Alert Details</b>

<b>Summary:</b>
• Total Alerts: {alert_status["alert_count"]}
• Status: {alert_status["status"].title()}
• Last Check: {alert_status["last_check"]}

<b>Alert Breakdown:</b>
            """

            for i, alert in enumerate(alert_status["alerts"][:5], 1):
                msg += f"""
<b>Alert {i}:</b>
• Type: {alert["type"].title()}
• Category: {alert["category"].title()}
• Message: {alert["message"]}
• Threshold: {alert.get("threshold", "N/A")}
                """

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="← Back", callback_data="dashboard_back")]
            ]
        )

        await callback_query.message.edit_text(
            msg.strip(), reply_markup=keyboard, parse_mode="HTML"
        )

    async def _handle_refresh_alerts(self, callback_query: CallbackQuery) -> None:
        """Handle refresh alerts"""
        await callback_query.answer("Refreshing alerts...")

        alert_status = await self.dashboard_manager.get_alert_status()
        alerts_msg = await self._format_alerts_status(alert_status)
        keyboard = self._create_alerts_keyboard()

        await callback_query.message.edit_text(
            alerts_msg, reply_markup=keyboard, parse_mode="HTML"
        )

    async def _is_admin_user(self, user_id: int) -> bool:
        """Check if user has admin privileges"""
        try:
            user = await self.db.get_user_by_telegram_id(user_id)
            return bool(user and user.get("is_admin", False))
        except Exception:
            return False
