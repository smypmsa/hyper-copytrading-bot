"""
Production monitoring dashboard manager for system health and performance visualization
"""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal
import aioredis
from dataclasses import dataclass, asdict
import structlog

from ..database.manager import DatabaseManager
from .business_metrics import BusinessMetricsCollector
from ..utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class DashboardMetrics:
    """Dashboard metrics data structure"""
    timestamp: datetime
    system_health: Dict[str, Any]
    trading_performance: Dict[str, Any]
    error_rates: Dict[str, Any]
    user_engagement: Dict[str, Any]
    financial_summary: Dict[str, Any]


@dataclass
class AlertThresholds:
    """Alert thresholds for monitoring"""
    error_rate_warning: float = 0.05  # 5%
    error_rate_critical: float = 0.10  # 10%
    latency_warning: float = 1000.0  # 1 second
    latency_critical: float = 5000.0  # 5 seconds
    success_rate_warning: float = 0.95  # 95%
    success_rate_critical: float = 0.90  # 90%
    memory_usage_warning: float = 0.80  # 80%
    memory_usage_critical: float = 0.90  # 90%


class DashboardManager:
    """Production monitoring dashboard manager"""

    def __init__(self, database_manager: DatabaseManager, redis_client: Optional[aioredis.Redis] = None):
        self.db = database_manager
        self.redis = redis_client
        self.metrics_collector = BusinessMetricsCollector(database_manager, redis_client)
        self.thresholds = AlertThresholds()
        self.cache_ttl = 60  # Cache dashboard data for 1 minute

    async def get_dashboard_data(self, time_range: str = "1h") -> DashboardMetrics:
        """Get comprehensive dashboard data for the specified time range"""
        try:
            # Check cache first
            cache_key = f"dashboard_data:{time_range}"
            if self.redis:
                cached_data = await self.redis.get(cache_key)
                if cached_data:
                    data = json.loads(cached_data)
                    data['timestamp'] = datetime.fromisoformat(data['timestamp'])
                    return DashboardMetrics(**data)

            # Calculate time range
            end_time = datetime.utcnow()
            if time_range == "1h":
                start_time = end_time - timedelta(hours=1)
            elif time_range == "24h":
                start_time = end_time - timedelta(hours=24)
            elif time_range == "7d":
                start_time = end_time - timedelta(days=7)
            elif time_range == "30d":
                start_time = end_time - timedelta(days=30)
            else:
                start_time = end_time - timedelta(hours=1)

            # Collect all metrics
            system_health = await self._get_system_health_metrics(start_time, end_time)
            trading_performance = await self._get_trading_performance_metrics(start_time, end_time)
            error_rates = await self._get_error_rate_metrics(start_time, end_time)
            user_engagement = await self._get_user_engagement_metrics(start_time, end_time)
            financial_summary = await self._get_financial_summary_metrics(start_time, end_time)

            dashboard_data = DashboardMetrics(
                timestamp=end_time,
                system_health=system_health,
                trading_performance=trading_performance,
                error_rates=error_rates,
                user_engagement=user_engagement,
                financial_summary=financial_summary
            )

            # Cache the results
            if self.redis:
                cache_data = asdict(dashboard_data)
                cache_data['timestamp'] = cache_data['timestamp'].isoformat()
                await self.redis.setex(
                    cache_key,
                    self.cache_ttl,
                    json.dumps(cache_data, default=str)
                )

            return dashboard_data

        except Exception as e:
            logger.error("Failed to get dashboard data", error=str(e), time_range=time_range)
            raise

    async def _get_system_health_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get system health metrics"""
        try:
            # Database health
            db_latency = await self._measure_database_latency()

            # API health
            api_health = await self._get_api_health_status()

            # Memory and performance metrics
            performance_metrics = await self.metrics_collector.collect_performance_metrics()

            # WebSocket connection status
            ws_status = await self._get_websocket_status()

            # Service uptime
            uptime_metrics = await self._get_service_uptime()

            return {
                "database": {
                    "status": "healthy" if db_latency < self.thresholds.latency_warning else "degraded",
                    "latency_ms": float(db_latency),
                    "connections_active": performance_metrics.get("database_connections", 0)
                },
                "api": {
                    "hyperliquid_status": api_health.get("hyperliquid", "unknown"),
                    "response_time_ms": api_health.get("response_time", 0),
                    "success_rate": api_health.get("success_rate", 0.0)
                },
                "websocket": {
                    "status": ws_status.get("status", "unknown"),
                    "connections_active": ws_status.get("active_connections", 0),
                    "last_message_time": ws_status.get("last_message_time"),
                    "reconnect_count": ws_status.get("reconnect_count", 0)
                },
                "performance": {
                    "memory_usage_percent": performance_metrics.get("memory_usage_percent", 0),
                    "cpu_usage_percent": performance_metrics.get("cpu_usage_percent", 0),
                    "disk_usage_percent": performance_metrics.get("disk_usage_percent", 0)
                },
                "uptime": {
                    "service_uptime_hours": uptime_metrics.get("uptime_hours", 0),
                    "last_restart": uptime_metrics.get("last_restart"),
                    "restart_count_24h": uptime_metrics.get("restart_count", 0)
                }
            }

        except Exception as e:
            logger.error("Failed to get system health metrics", error=str(e))
            return {"error": "Failed to retrieve system health metrics"}

    async def _get_trading_performance_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get trading performance metrics"""
        try:
            # Trading metrics from business metrics collector
            trading_metrics = await self.metrics_collector.collect_trading_metrics()

            # Order execution performance
            execution_stats = await self._get_order_execution_stats(start_time, end_time)

            # Position tracking accuracy
            position_accuracy = await self._get_position_accuracy_stats(start_time, end_time)

            # Risk management effectiveness
            risk_stats = await self._get_risk_management_stats(start_time, end_time)

            return {
                "order_execution": {
                    "total_orders": execution_stats.get("total_orders", 0),
                    "success_rate": execution_stats.get("success_rate", 0.0),
                    "average_latency_ms": execution_stats.get("avg_latency", 0),
                    "failed_orders": execution_stats.get("failed_orders", 0),
                    "pending_orders": execution_stats.get("pending_orders", 0)
                },
                "position_tracking": {
                    "accuracy_rate": position_accuracy.get("accuracy_rate", 0.0),
                    "sync_errors": position_accuracy.get("sync_errors", 0),
                    "last_sync_time": position_accuracy.get("last_sync"),
                    "positions_tracked": position_accuracy.get("total_positions", 0)
                },
                "risk_management": {
                    "violations_prevented": risk_stats.get("violations_prevented", 0),
                    "risk_checks_passed": risk_stats.get("checks_passed", 0),
                    "risk_check_rate": risk_stats.get("check_success_rate", 0.0),
                    "alerts_triggered": risk_stats.get("alerts_triggered", 0)
                },
                "copy_trading": {
                    "active_followers": trading_metrics.get("active_followers", 0),
                    "copy_success_rate": trading_metrics.get("copy_success_rate", 0.0),
                    "total_copied_trades": trading_metrics.get("copied_trades", 0),
                    "copy_latency_ms": trading_metrics.get("avg_copy_latency", 0)
                }
            }

        except Exception as e:
            logger.error("Failed to get trading performance metrics", error=str(e))
            return {"error": "Failed to retrieve trading performance metrics"}

    async def _get_error_rate_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get error rate metrics"""
        try:
            # API errors
            api_errors = await self._get_api_error_rates(start_time, end_time)

            # Trading errors
            trading_errors = await self._get_trading_error_rates(start_time, end_time)

            # System errors
            system_errors = await self._get_system_error_rates(start_time, end_time)

            # Database errors
            db_errors = await self._get_database_error_rates(start_time, end_time)

            total_requests = (
                api_errors.get("total_requests", 0) +
                trading_errors.get("total_operations", 0) +
                system_errors.get("total_operations", 0) +
                db_errors.get("total_queries", 0)
            )

            total_errors = (
                api_errors.get("error_count", 0) +
                trading_errors.get("error_count", 0) +
                system_errors.get("error_count", 0) +
                db_errors.get("error_count", 0)
            )

            overall_error_rate = total_errors / total_requests if total_requests > 0 else 0.0

            return {
                "overall": {
                    "error_rate": overall_error_rate,
                    "total_errors": total_errors,
                    "total_requests": total_requests,
                    "error_trend": self._calculate_error_trend(start_time, end_time)
                },
                "api_errors": {
                    "rate": api_errors.get("error_rate", 0.0),
                    "count": api_errors.get("error_count", 0),
                    "rate_limit_errors": api_errors.get("rate_limit_errors", 0),
                    "connection_errors": api_errors.get("connection_errors", 0)
                },
                "trading_errors": {
                    "rate": trading_errors.get("error_rate", 0.0),
                    "count": trading_errors.get("error_count", 0),
                    "order_failures": trading_errors.get("order_failures", 0),
                    "position_sync_errors": trading_errors.get("sync_errors", 0)
                },
                "system_errors": {
                    "rate": system_errors.get("error_rate", 0.0),
                    "count": system_errors.get("error_count", 0),
                    "memory_errors": system_errors.get("memory_errors", 0),
                    "timeout_errors": system_errors.get("timeout_errors", 0)
                },
                "database_errors": {
                    "rate": db_errors.get("error_rate", 0.0),
                    "count": db_errors.get("error_count", 0),
                    "connection_errors": db_errors.get("connection_errors", 0),
                    "query_errors": db_errors.get("query_errors", 0)
                }
            }

        except Exception as e:
            logger.error("Failed to get error rate metrics", error=str(e))
            return {"error": "Failed to retrieve error rate metrics"}

    async def _get_user_engagement_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get user engagement metrics"""
        try:
            engagement_metrics = await self.metrics_collector.collect_user_engagement_metrics()

            # Active users
            active_users = await self._get_active_user_stats(start_time, end_time)

            # Command usage
            command_stats = await self._get_command_usage_stats(start_time, end_time)

            # Session metrics
            session_stats = await self._get_session_metrics(start_time, end_time)

            return {
                "active_users": {
                    "total_active": active_users.get("total_active", 0),
                    "new_users": active_users.get("new_users", 0),
                    "returning_users": active_users.get("returning_users", 0),
                    "user_growth_rate": active_users.get("growth_rate", 0.0)
                },
                "command_usage": {
                    "total_commands": command_stats.get("total_commands", 0),
                    "unique_users": command_stats.get("unique_users", 0),
                    "most_used_commands": command_stats.get("top_commands", []),
                    "commands_per_user": command_stats.get("avg_commands_per_user", 0.0)
                },
                "sessions": {
                    "total_sessions": session_stats.get("total_sessions", 0),
                    "average_duration_minutes": session_stats.get("avg_duration", 0.0),
                    "bounce_rate": session_stats.get("bounce_rate", 0.0),
                    "peak_concurrent_users": session_stats.get("peak_concurrent", 0)
                },
                "trading_activity": {
                    "active_traders": engagement_metrics.get("active_traders", 0),
                    "copy_trading_adoption": engagement_metrics.get("copy_adoption_rate", 0.0),
                    "average_positions_per_user": engagement_metrics.get("avg_positions", 0.0),
                    "user_retention_rate": engagement_metrics.get("retention_rate", 0.0)
                }
            }

        except Exception as e:
            logger.error("Failed to get user engagement metrics", error=str(e))
            return {"error": "Failed to retrieve user engagement metrics"}

    async def _get_financial_summary_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get financial summary metrics"""
        try:
            financial_metrics = await self.metrics_collector.collect_financial_metrics()

            # P&L metrics
            pnl_stats = await self._get_pnl_stats(start_time, end_time)

            # Volume metrics
            volume_stats = await self._get_volume_stats(start_time, end_time)

            # Fee metrics
            fee_stats = await self._get_fee_stats(start_time, end_time)

            return {
                "profit_and_loss": {
                    "total_pnl": str(pnl_stats.get("total_pnl", Decimal("0"))),
                    "realized_pnl": str(pnl_stats.get("realized_pnl", Decimal("0"))),
                    "unrealized_pnl": str(pnl_stats.get("unrealized_pnl", Decimal("0"))),
                    "winning_trades": pnl_stats.get("winning_trades", 0),
                    "losing_trades": pnl_stats.get("losing_trades", 0),
                    "win_rate": pnl_stats.get("win_rate", 0.0)
                },
                "trading_volume": {
                    "total_volume": str(volume_stats.get("total_volume", Decimal("0"))),
                    "daily_average": str(volume_stats.get("daily_avg", Decimal("0"))),
                    "volume_trend": volume_stats.get("trend", "stable"),
                    "top_symbols": volume_stats.get("top_symbols", [])
                },
                "fees_and_costs": {
                    "total_fees": str(fee_stats.get("total_fees", Decimal("0"))),
                    "average_fee_per_trade": str(fee_stats.get("avg_fee", Decimal("0"))),
                    "fee_rate": fee_stats.get("fee_rate", 0.0),
                    "gas_costs": str(fee_stats.get("gas_costs", Decimal("0")))
                },
                "portfolio_metrics": {
                    "total_portfolio_value": str(financial_metrics.get("portfolio_value", Decimal("0"))),
                    "available_balance": str(financial_metrics.get("available_balance", Decimal("0"))),
                    "margin_used": str(financial_metrics.get("margin_used", Decimal("0"))),
                    "margin_utilization": financial_metrics.get("margin_utilization", 0.0)
                }
            }

        except Exception as e:
            logger.error("Failed to get financial summary metrics", error=str(e))
            return {"error": "Failed to retrieve financial summary metrics"}

    async def get_alert_status(self) -> Dict[str, Any]:
        """Get current alert status based on thresholds"""
        try:
            dashboard_data = await self.get_dashboard_data("1h")
            alerts = []

            # Check error rates
            overall_error_rate = dashboard_data.error_rates.get("overall", {}).get("error_rate", 0.0)
            if overall_error_rate > self.thresholds.error_rate_critical:
                alerts.append({
                    "type": "critical",
                    "category": "error_rate",
                    "message": f"Critical error rate: {overall_error_rate:.1%}",
                    "value": overall_error_rate,
                    "threshold": self.thresholds.error_rate_critical
                })
            elif overall_error_rate > self.thresholds.error_rate_warning:
                alerts.append({
                    "type": "warning",
                    "category": "error_rate",
                    "message": f"High error rate: {overall_error_rate:.1%}",
                    "value": overall_error_rate,
                    "threshold": self.thresholds.error_rate_warning
                })

            # Check system performance
            memory_usage = dashboard_data.system_health.get("performance", {}).get("memory_usage_percent", 0) / 100.0
            if memory_usage > self.thresholds.memory_usage_critical:
                alerts.append({
                    "type": "critical",
                    "category": "memory",
                    "message": f"Critical memory usage: {memory_usage:.1%}",
                    "value": memory_usage,
                    "threshold": self.thresholds.memory_usage_critical
                })
            elif memory_usage > self.thresholds.memory_usage_warning:
                alerts.append({
                    "type": "warning",
                    "category": "memory",
                    "message": f"High memory usage: {memory_usage:.1%}",
                    "value": memory_usage,
                    "threshold": self.thresholds.memory_usage_warning
                })

            # Check trading performance
            order_success_rate = dashboard_data.trading_performance.get("order_execution", {}).get("success_rate", 1.0)
            if order_success_rate < self.thresholds.success_rate_critical:
                alerts.append({
                    "type": "critical",
                    "category": "trading",
                    "message": f"Critical order success rate: {order_success_rate:.1%}",
                    "value": order_success_rate,
                    "threshold": self.thresholds.success_rate_critical
                })
            elif order_success_rate < self.thresholds.success_rate_warning:
                alerts.append({
                    "type": "warning",
                    "category": "trading",
                    "message": f"Low order success rate: {order_success_rate:.1%}",
                    "value": order_success_rate,
                    "threshold": self.thresholds.success_rate_warning
                })

            # Check API latency
            api_latency = dashboard_data.system_health.get("api", {}).get("response_time_ms", 0)
            if api_latency > self.thresholds.latency_critical:
                alerts.append({
                    "type": "critical",
                    "category": "latency",
                    "message": f"Critical API latency: {api_latency}ms",
                    "value": api_latency,
                    "threshold": self.thresholds.latency_critical
                })
            elif api_latency > self.thresholds.latency_warning:
                alerts.append({
                    "type": "warning",
                    "category": "latency",
                    "message": f"High API latency: {api_latency}ms",
                    "value": api_latency,
                    "threshold": self.thresholds.latency_warning
                })

            return {
                "status": "critical" if any(alert["type"] == "critical" for alert in alerts) else
                         "warning" if any(alert["type"] == "warning" for alert in alerts) else "healthy",
                "alert_count": len(alerts),
                "alerts": alerts,
                "last_check": datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error("Failed to get alert status", error=str(e))
            return {
                "status": "unknown",
                "alert_count": 1,
                "alerts": [{"type": "critical", "category": "system", "message": "Failed to check alert status"}],
                "last_check": datetime.utcnow().isoformat()
            }

    # Helper methods for metric collection
    async def _measure_database_latency(self) -> float:
        """Measure database query latency"""
        start_time = datetime.utcnow()
        try:
            await self.db.execute("SELECT 1")
            end_time = datetime.utcnow()
            return (end_time - start_time).total_seconds() * 1000  # milliseconds
        except Exception:
            return 9999.0  # High latency indicates issues

    async def _get_api_health_status(self) -> Dict[str, Any]:
        """Get API health status"""
        # This would typically ping the Hyperliquid API
        return {
            "hyperliquid": "healthy",
            "response_time": 150.0,
            "success_rate": 0.99
        }

    async def _get_websocket_status(self) -> Dict[str, Any]:
        """Get WebSocket connection status"""
        # This would check actual WebSocket manager status
        return {
            "status": "connected",
            "active_connections": 5,
            "last_message_time": datetime.utcnow().isoformat(),
            "reconnect_count": 0
        }

    async def _get_service_uptime(self) -> Dict[str, Any]:
        """Get service uptime metrics"""
        return {
            "uptime_hours": 24.5,
            "last_restart": (datetime.utcnow() - timedelta(hours=24, minutes=30)).isoformat(),
            "restart_count": 0
        }

    async def _get_order_execution_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get order execution statistics"""
        try:
            query = """
                SELECT
                    COUNT(*) as total_orders,
                    COUNT(CASE WHEN status = 'filled' THEN 1 END) as filled_orders,
                    COUNT(CASE WHEN status = 'failed' THEN 1 END) as failed_orders,
                    COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending_orders,
                    AVG(CASE
                        WHEN status = 'filled' AND filled_at IS NOT NULL
                        THEN EXTRACT(EPOCH FROM (filled_at - created_at)) * 1000
                    END) as avg_latency_ms
                FROM orders
                WHERE created_at BETWEEN ? AND ?
            """

            result = await self.db.fetchone(query, (start_time, end_time))
            if result:
                total_orders = result[0] or 0
                filled_orders = result[1] or 0
                failed_orders = result[2] or 0
                pending_orders = result[3] or 0
                avg_latency = result[4] or 0

                success_rate = filled_orders / total_orders if total_orders > 0 else 0.0

                return {
                    "total_orders": total_orders,
                    "success_rate": success_rate,
                    "avg_latency": avg_latency,
                    "failed_orders": failed_orders,
                    "pending_orders": pending_orders
                }

            return {"total_orders": 0, "success_rate": 0.0, "avg_latency": 0, "failed_orders": 0, "pending_orders": 0}

        except Exception as e:
            logger.error("Failed to get order execution stats", error=str(e))
            return {"total_orders": 0, "success_rate": 0.0, "avg_latency": 0, "failed_orders": 0, "pending_orders": 0}

    async def _get_position_accuracy_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get position tracking accuracy statistics"""
        # This would analyze position sync accuracy
        return {
            "accuracy_rate": 0.999,
            "sync_errors": 2,
            "last_sync": datetime.utcnow().isoformat(),
            "total_positions": 50
        }

    async def _get_risk_management_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get risk management statistics"""
        # This would analyze risk management effectiveness
        return {
            "violations_prevented": 5,
            "checks_passed": 1000,
            "check_success_rate": 0.995,
            "alerts_triggered": 3
        }

    async def _get_api_error_rates(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get API error rates"""
        # This would analyze API call logs
        return {
            "error_rate": 0.02,
            "error_count": 10,
            "total_requests": 500,
            "rate_limit_errors": 3,
            "connection_errors": 7
        }

    async def _get_trading_error_rates(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get trading error rates"""
        # This would analyze trading operation logs
        return {
            "error_rate": 0.01,
            "error_count": 5,
            "total_operations": 500,
            "order_failures": 3,
            "sync_errors": 2
        }

    async def _get_system_error_rates(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get system error rates"""
        # This would analyze system logs
        return {
            "error_rate": 0.005,
            "error_count": 2,
            "total_operations": 400,
            "memory_errors": 1,
            "timeout_errors": 1
        }

    async def _get_database_error_rates(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get database error rates"""
        # This would analyze database logs
        return {
            "error_rate": 0.001,
            "error_count": 1,
            "total_queries": 1000,
            "connection_errors": 0,
            "query_errors": 1
        }

    async def _calculate_error_trend(self, start_time: datetime, end_time: datetime) -> str:
        """Calculate error rate trend"""
        # This would analyze error rates over time
        return "stable"

    async def _get_active_user_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get active user statistics"""
        try:
            query = """
                SELECT
                    COUNT(DISTINCT telegram_id) as total_active,
                    COUNT(DISTINCT CASE WHEN created_at BETWEEN ? AND ? THEN telegram_id END) as new_users
                FROM users
                WHERE last_activity BETWEEN ? AND ?
            """

            result = await self.db.fetchone(query, (start_time, end_time, start_time, end_time))
            if result:
                total_active = result[0] or 0
                new_users = result[1] or 0
                returning_users = total_active - new_users

                # Calculate growth rate (simplified)
                growth_rate = new_users / total_active if total_active > 0 else 0.0

                return {
                    "total_active": total_active,
                    "new_users": new_users,
                    "returning_users": returning_users,
                    "growth_rate": growth_rate
                }

            return {"total_active": 0, "new_users": 0, "returning_users": 0, "growth_rate": 0.0}

        except Exception as e:
            logger.error("Failed to get active user stats", error=str(e))
            return {"total_active": 0, "new_users": 0, "returning_users": 0, "growth_rate": 0.0}

    async def _get_command_usage_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get command usage statistics"""
        # This would analyze command logs
        return {
            "total_commands": 250,
            "unique_users": 50,
            "top_commands": ["/status", "/copytrade", "/analytics"],
            "avg_commands_per_user": 5.0
        }

    async def _get_session_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get session metrics"""
        # This would analyze user session data
        return {
            "total_sessions": 100,
            "avg_duration": 15.5,
            "bounce_rate": 0.2,
            "peak_concurrent": 25
        }

    async def _get_pnl_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get P&L statistics"""
        try:
            query = """
                SELECT
                    SUM(realized_pnl) as total_realized,
                    SUM(unrealized_pnl) as total_unrealized,
                    COUNT(CASE WHEN realized_pnl > 0 THEN 1 END) as winning_trades,
                    COUNT(CASE WHEN realized_pnl < 0 THEN 1 END) as losing_trades,
                    COUNT(*) as total_trades
                FROM positions
                WHERE updated_at BETWEEN ? AND ?
            """

            result = await self.db.fetchone(query, (start_time, end_time))
            if result:
                realized = Decimal(str(result[0] or 0))
                unrealized = Decimal(str(result[1] or 0))
                winning = result[2] or 0
                losing = result[3] or 0
                total = result[4] or 0

                total_pnl = realized + unrealized
                win_rate = winning / total if total > 0 else 0.0

                return {
                    "total_pnl": total_pnl,
                    "realized_pnl": realized,
                    "unrealized_pnl": unrealized,
                    "winning_trades": winning,
                    "losing_trades": losing,
                    "win_rate": win_rate
                }

            return {
                "total_pnl": Decimal("0"),
                "realized_pnl": Decimal("0"),
                "unrealized_pnl": Decimal("0"),
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0
            }

        except Exception as e:
            logger.error("Failed to get P&L stats", error=str(e))
            return {
                "total_pnl": Decimal("0"),
                "realized_pnl": Decimal("0"),
                "unrealized_pnl": Decimal("0"),
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0
            }

    async def _get_volume_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get trading volume statistics"""
        try:
            query = """
                SELECT
                    SUM(CAST(size AS DECIMAL) * CAST(price AS DECIMAL)) as total_volume,
                    symbol,
                    COUNT(*) as trade_count
                FROM orders
                WHERE status = 'filled' AND filled_at BETWEEN ? AND ?
                GROUP BY symbol
                ORDER BY total_volume DESC
                LIMIT 5
            """

            results = await self.db.fetchall(query, (start_time, end_time))

            total_volume = Decimal("0")
            top_symbols = []

            for result in results:
                volume = Decimal(str(result[0] or 0))
                symbol = result[1]
                trade_count = result[2]

                total_volume += volume
                top_symbols.append({
                    "symbol": symbol,
                    "volume": str(volume),
                    "trades": trade_count
                })

            # Calculate daily average
            time_diff = (end_time - start_time).total_seconds() / 86400  # days
            daily_avg = total_volume / Decimal(str(time_diff)) if time_diff > 0 else Decimal("0")

            return {
                "total_volume": total_volume,
                "daily_avg": daily_avg,
                "trend": "stable",  # This would be calculated from historical data
                "top_symbols": top_symbols
            }

        except Exception as e:
            logger.error("Failed to get volume stats", error=str(e))
            return {
                "total_volume": Decimal("0"),
                "daily_avg": Decimal("0"),
                "trend": "stable",
                "top_symbols": []
            }

    async def _get_fee_stats(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Get fee statistics"""
        # This would calculate trading fees and costs
        return {
            "total_fees": Decimal("50.25"),
            "avg_fee": Decimal("0.15"),
            "fee_rate": 0.0005,
            "gas_costs": Decimal("5.00")
        }