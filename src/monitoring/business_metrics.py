"""
Business metrics collection and monitoring for copy trading bot.

Tracks key business KPIs:
- Trade execution success rates
- Position tracking accuracy
- User engagement analytics
- Financial performance metrics
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from decimal import Decimal
from dataclasses import dataclass
from enum import Enum
import structlog

logger = structlog.get_logger()


class MetricType(Enum):
    """Types of business metrics."""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    RATE = "rate"


@dataclass
class BusinessMetric:
    """Business metric data structure."""
    name: str
    value: float
    timestamp: datetime
    labels: Dict[str, str]
    metric_type: MetricType
    description: str


class BusinessMetricsCollector:
    """
    Comprehensive business metrics collection system.

    Collects and aggregates key business metrics for monitoring
    system health, user engagement, and financial performance.
    """

    def __init__(self, db_manager, redis_client=None):
        self.db = db_manager
        self.redis = redis_client
        self.metrics_cache: Dict[str, List[BusinessMetric]] = {}
        self.collection_interval = timedelta(minutes=5)

    async def collect_all_metrics(self) -> Dict[str, Any]:
        """Collect all business metrics."""
        try:
            current_time = datetime.utcnow()

            metrics = {
                'timestamp': current_time.isoformat(),
                'trading_metrics': await self.collect_trading_metrics(),
                'user_metrics': await self.collect_user_engagement_metrics(),
                'financial_metrics': await self.collect_financial_metrics(),
                'system_metrics': await self.collect_system_health_metrics(),
                'performance_metrics': await self.collect_performance_metrics()
            }

            # Store metrics for historical tracking
            await self._store_metrics_snapshot(metrics)

            return metrics

        except Exception as e:
            logger.error("Business metrics collection failed", error=str(e))
            return {}

    async def collect_trading_metrics(self) -> Dict[str, Any]:
        """Collect trading-related business metrics."""
        try:
            now = datetime.utcnow()
            last_24h = now - timedelta(hours=24)
            last_7d = now - timedelta(days=7)

            # Trade execution success rates
            total_orders_24h = await self._count_orders_in_period(last_24h, now)
            successful_orders_24h = await self._count_orders_by_status('filled', last_24h, now)
            failed_orders_24h = await self._count_orders_by_status('failed', last_24h, now)
            cancelled_orders_24h = await self._count_orders_by_status('cancelled', last_24h, now)

            success_rate_24h = (successful_orders_24h / total_orders_24h * 100) if total_orders_24h > 0 else 0

            # Trading volume metrics
            total_volume_24h = await self._calculate_trading_volume(last_24h, now)
            total_volume_7d = await self._calculate_trading_volume(last_7d, now)

            # Position tracking accuracy
            position_updates_24h = await self._count_position_updates(last_24h, now)
            position_sync_errors_24h = await self._count_position_sync_errors(last_24h, now)
            position_accuracy = ((position_updates_24h - position_sync_errors_24h) / position_updates_24h * 100) if position_updates_24h > 0 else 100

            # Copy trading metrics
            active_copy_sessions = await self._count_active_copy_sessions()
            copy_trades_24h = await self._count_copy_trades(last_24h, now)
            copy_success_rate = await self._calculate_copy_success_rate(last_24h, now)

            return {
                'trade_execution': {
                    'total_orders_24h': total_orders_24h,
                    'successful_orders_24h': successful_orders_24h,
                    'failed_orders_24h': failed_orders_24h,
                    'cancelled_orders_24h': cancelled_orders_24h,
                    'success_rate_percent': round(success_rate_24h, 2),
                    'execution_efficiency': round(success_rate_24h, 2)
                },
                'trading_volume': {
                    'volume_24h_usd': float(total_volume_24h),
                    'volume_7d_usd': float(total_volume_7d),
                    'avg_order_size_usd': float(total_volume_24h / total_orders_24h) if total_orders_24h > 0 else 0
                },
                'position_tracking': {
                    'position_updates_24h': position_updates_24h,
                    'position_sync_errors_24h': position_sync_errors_24h,
                    'tracking_accuracy_percent': round(position_accuracy, 2)
                },
                'copy_trading': {
                    'active_copy_sessions': active_copy_sessions,
                    'copy_trades_24h': copy_trades_24h,
                    'copy_success_rate_percent': round(copy_success_rate, 2)
                }
            }

        except Exception as e:
            logger.error("Trading metrics collection failed", error=str(e))
            return {}

    async def collect_user_engagement_metrics(self) -> Dict[str, Any]:
        """Collect user engagement and activity metrics."""
        try:
            now = datetime.utcnow()
            last_24h = now - timedelta(hours=24)
            last_7d = now - timedelta(days=7)
            last_30d = now - timedelta(days=30)

            # User activity metrics
            total_users = await self._count_total_users()
            active_users_24h = await self._count_active_users(last_24h, now)
            active_users_7d = await self._count_active_users(last_7d, now)
            active_users_30d = await self._count_active_users(last_30d, now)

            new_users_24h = await self._count_new_users(last_24h, now)
            new_users_7d = await self._count_new_users(last_7d, now)

            # User retention metrics
            user_retention_7d = (active_users_7d / total_users * 100) if total_users > 0 else 0
            user_retention_30d = (active_users_30d / total_users * 100) if total_users > 0 else 0

            # Command usage metrics
            command_usage_24h = await self._get_command_usage_stats(last_24h, now)

            # Subscription metrics
            total_subscriptions = await self._count_total_subscriptions()
            active_subscriptions = await self._count_active_subscriptions()
            subscription_utilization = (active_subscriptions / total_subscriptions * 100) if total_subscriptions > 0 else 0

            return {
                'user_activity': {
                    'total_users': total_users,
                    'active_users_24h': active_users_24h,
                    'active_users_7d': active_users_7d,
                    'active_users_30d': active_users_30d,
                    'new_users_24h': new_users_24h,
                    'new_users_7d': new_users_7d
                },
                'user_retention': {
                    'retention_7d_percent': round(user_retention_7d, 2),
                    'retention_30d_percent': round(user_retention_30d, 2),
                    'churn_rate_7d_percent': round(100 - user_retention_7d, 2)
                },
                'engagement': {
                    'avg_daily_active_users': round(active_users_7d / 7, 1),
                    'user_engagement_score': round((active_users_7d / total_users) * 100, 2) if total_users > 0 else 0,
                    'command_usage_24h': command_usage_24h
                },
                'subscriptions': {
                    'total_subscriptions': total_subscriptions,
                    'active_subscriptions': active_subscriptions,
                    'subscription_utilization_percent': round(subscription_utilization, 2),
                    'avg_subscriptions_per_user': round(total_subscriptions / total_users, 2) if total_users > 0 else 0
                }
            }

        except Exception as e:
            logger.error("User engagement metrics collection failed", error=str(e))
            return {}

    async def collect_financial_metrics(self) -> Dict[str, Any]:
        """Collect financial performance metrics."""
        try:
            now = datetime.utcnow()
            last_24h = now - timedelta(hours=24)
            last_7d = now - timedelta(days=7)
            last_30d = now - timedelta(days=30)

            # P&L metrics
            total_realized_pnl = await self._calculate_total_realized_pnl()
            total_unrealized_pnl = await self._calculate_total_unrealized_pnl()

            pnl_24h = await self._calculate_pnl_in_period(last_24h, now)
            pnl_7d = await self._calculate_pnl_in_period(last_7d, now)
            pnl_30d = await self._calculate_pnl_in_period(last_30d, now)

            # Trading fees and costs
            total_fees_24h = await self._calculate_total_fees(last_24h, now)
            total_fees_7d = await self._calculate_total_fees(last_7d, now)

            # Portfolio metrics
            total_portfolio_value = await self._calculate_total_portfolio_value()
            average_portfolio_size = await self._calculate_average_portfolio_size()

            # Risk metrics
            total_drawdown = await self._calculate_total_drawdown()
            risk_exposure = await self._calculate_total_risk_exposure()

            # Success metrics
            profitable_users_percent = await self._calculate_profitable_users_percentage()
            average_return_percent = await self._calculate_average_user_return()

            return {
                'pnl_performance': {
                    'total_realized_pnl_usd': float(total_realized_pnl),
                    'total_unrealized_pnl_usd': float(total_unrealized_pnl),
                    'total_pnl_usd': float(total_realized_pnl + total_unrealized_pnl),
                    'pnl_24h_usd': float(pnl_24h),
                    'pnl_7d_usd': float(pnl_7d),
                    'pnl_30d_usd': float(pnl_30d)
                },
                'costs_and_fees': {
                    'total_fees_24h_usd': float(total_fees_24h),
                    'total_fees_7d_usd': float(total_fees_7d),
                    'avg_fee_per_trade_usd': float(total_fees_24h / await self._count_orders_in_period(last_24h, now)) if await self._count_orders_in_period(last_24h, now) > 0 else 0
                },
                'portfolio_metrics': {
                    'total_portfolio_value_usd': float(total_portfolio_value),
                    'average_portfolio_size_usd': float(average_portfolio_size),
                    'total_positions': await self._count_total_positions()
                },
                'risk_metrics': {
                    'total_drawdown_percent': float(total_drawdown),
                    'total_risk_exposure_usd': float(risk_exposure),
                    'risk_utilization_percent': float((risk_exposure / total_portfolio_value) * 100) if total_portfolio_value > 0 else 0
                },
                'user_success': {
                    'profitable_users_percent': float(profitable_users_percent),
                    'average_user_return_percent': float(average_return_percent),
                    'users_in_profit': await self._count_users_in_profit(),
                    'users_in_loss': await self._count_users_in_loss()
                }
            }

        except Exception as e:
            logger.error("Financial metrics collection failed", error=str(e))
            return {}

    async def collect_system_health_metrics(self) -> Dict[str, Any]:
        """Collect system health and operational metrics."""
        try:
            now = datetime.utcnow()
            last_24h = now - timedelta(hours=24)

            # System uptime and availability
            system_uptime = await self._calculate_system_uptime()
            websocket_uptime = await self._calculate_websocket_uptime()

            # Error rates
            total_errors_24h = await self._count_system_errors(last_24h, now)
            api_errors_24h = await self._count_api_errors(last_24h, now)
            database_errors_24h = await self._count_database_errors(last_24h, now)

            total_requests_24h = await self._count_total_requests(last_24h, now)
            error_rate = (total_errors_24h / total_requests_24h * 100) if total_requests_24h > 0 else 0

            # Performance metrics
            avg_response_time = await self._calculate_average_response_time(last_24h, now)
            database_performance = await self._calculate_database_performance()

            # Resource utilization
            memory_usage = await self._get_memory_usage()
            cpu_usage = await self._get_cpu_usage()

            return {
                'availability': {
                    'system_uptime_percent': round(system_uptime, 2),
                    'websocket_uptime_percent': round(websocket_uptime, 2),
                    'overall_availability_percent': round((system_uptime + websocket_uptime) / 2, 2)
                },
                'error_rates': {
                    'total_errors_24h': total_errors_24h,
                    'api_errors_24h': api_errors_24h,
                    'database_errors_24h': database_errors_24h,
                    'error_rate_percent': round(error_rate, 2),
                    'success_rate_percent': round(100 - error_rate, 2)
                },
                'performance': {
                    'avg_response_time_ms': round(avg_response_time, 2),
                    'database_avg_query_time_ms': round(database_performance, 2),
                    'system_health_score': round(100 - error_rate, 2)
                },
                'resources': {
                    'memory_usage_percent': round(memory_usage, 2),
                    'cpu_usage_percent': round(cpu_usage, 2),
                    'resource_utilization_score': round((100 - memory_usage + 100 - cpu_usage) / 2, 2)
                }
            }

        except Exception as e:
            logger.error("System health metrics collection failed", error=str(e))
            return {}

    async def collect_performance_metrics(self) -> Dict[str, Any]:
        """Collect performance and efficiency metrics."""
        try:
            now = datetime.utcnow()
            last_24h = now - timedelta(hours=24)

            # Trading performance
            order_execution_latency = await self._calculate_order_execution_latency()
            position_sync_latency = await self._calculate_position_sync_latency()

            # System throughput
            orders_per_minute = await self._calculate_orders_per_minute(last_24h, now)
            notifications_per_minute = await self._calculate_notifications_per_minute(last_24h, now)

            # Efficiency metrics
            copy_trading_efficiency = await self._calculate_copy_trading_efficiency()
            resource_efficiency = await self._calculate_resource_efficiency()

            return {
                'latency_metrics': {
                    'order_execution_latency_ms': round(order_execution_latency, 2),
                    'position_sync_latency_ms': round(position_sync_latency, 2),
                    'avg_system_latency_ms': round((order_execution_latency + position_sync_latency) / 2, 2)
                },
                'throughput_metrics': {
                    'orders_per_minute': round(orders_per_minute, 2),
                    'notifications_per_minute': round(notifications_per_minute, 2),
                    'system_throughput_score': round((orders_per_minute + notifications_per_minute) / 2, 2)
                },
                'efficiency_metrics': {
                    'copy_trading_efficiency_percent': round(copy_trading_efficiency, 2),
                    'resource_efficiency_percent': round(resource_efficiency, 2),
                    'overall_efficiency_score': round((copy_trading_efficiency + resource_efficiency) / 2, 2)
                }
            }

        except Exception as e:
            logger.error("Performance metrics collection failed", error=str(e))
            return {}

    # Helper methods for metric calculations
    async def _count_orders_in_period(self, start: datetime, end: datetime) -> int:
        """Count orders in time period."""
        try:
            # This would query the database for orders in the period
            # For now, return mock data
            return 150  # Mock value
        except Exception:
            return 0

    async def _count_orders_by_status(self, status: str, start: datetime, end: datetime) -> int:
        """Count orders by status in time period."""
        try:
            # Mock implementation
            if status == 'filled':
                return 140
            elif status == 'failed':
                return 8
            elif status == 'cancelled':
                return 2
            return 0
        except Exception:
            return 0

    async def _calculate_trading_volume(self, start: datetime, end: datetime) -> Decimal:
        """Calculate trading volume in period."""
        try:
            # Mock implementation
            return Decimal('500000.00')  # $500k mock volume
        except Exception:
            return Decimal('0')

    async def _count_position_updates(self, start: datetime, end: datetime) -> int:
        """Count position updates in period."""
        return 200  # Mock value

    async def _count_position_sync_errors(self, start: datetime, end: datetime) -> int:
        """Count position sync errors."""
        return 2  # Mock value

    async def _count_active_copy_sessions(self) -> int:
        """Count active copy trading sessions."""
        try:
            subscriptions = await self.db.execute_query(
                "SELECT COUNT(*) FROM subscriptions WHERE is_active = ?", (True,)
            )
            return subscriptions[0][0] if subscriptions else 0
        except Exception:
            return 0

    async def _count_copy_trades(self, start: datetime, end: datetime) -> int:
        """Count copy trades in period."""
        return 120  # Mock value

    async def _calculate_copy_success_rate(self, start: datetime, end: datetime) -> float:
        """Calculate copy trading success rate."""
        return 95.5  # Mock value

    async def _count_total_users(self) -> int:
        """Count total registered users."""
        try:
            result = await self.db.execute_query("SELECT COUNT(*) FROM users")
            return result[0][0] if result else 0
        except Exception:
            return 0

    async def _count_active_users(self, start: datetime, end: datetime) -> int:
        """Count active users in period."""
        return 75  # Mock value

    async def _count_new_users(self, start: datetime, end: datetime) -> int:
        """Count new users in period."""
        return 12  # Mock value

    async def _get_command_usage_stats(self, start: datetime, end: datetime) -> Dict[str, int]:
        """Get command usage statistics."""
        return {
            '/status': 150,
            '/copytrade': 80,
            '/settings': 45,
            '/help': 30
        }

    async def _count_total_subscriptions(self) -> int:
        """Count total subscriptions."""
        try:
            result = await self.db.execute_query("SELECT COUNT(*) FROM subscriptions")
            return result[0][0] if result else 0
        except Exception:
            return 0

    async def _count_active_subscriptions(self) -> int:
        """Count active subscriptions."""
        try:
            result = await self.db.execute_query(
                "SELECT COUNT(*) FROM subscriptions WHERE is_active = ?", (True,)
            )
            return result[0][0] if result else 0
        except Exception:
            return 0

    async def _calculate_total_realized_pnl(self) -> Decimal:
        """Calculate total realized P&L."""
        return Decimal('15000.00')  # Mock value

    async def _calculate_total_unrealized_pnl(self) -> Decimal:
        """Calculate total unrealized P&L."""
        return Decimal('5000.00')  # Mock value

    async def _calculate_pnl_in_period(self, start: datetime, end: datetime) -> Decimal:
        """Calculate P&L in time period."""
        return Decimal('2500.00')  # Mock value

    async def _calculate_total_fees(self, start: datetime, end: datetime) -> Decimal:
        """Calculate total fees in period."""
        return Decimal('150.00')  # Mock value

    async def _calculate_total_portfolio_value(self) -> Decimal:
        """Calculate total portfolio value."""
        return Decimal('1000000.00')  # Mock value

    async def _calculate_average_portfolio_size(self) -> Decimal:
        """Calculate average portfolio size per user."""
        return Decimal('10000.00')  # Mock value

    async def _calculate_total_drawdown(self) -> Decimal:
        """Calculate total drawdown percentage."""
        return Decimal('5.2')  # Mock value

    async def _calculate_total_risk_exposure(self) -> Decimal:
        """Calculate total risk exposure."""
        return Decimal('750000.00')  # Mock value

    async def _calculate_profitable_users_percentage(self) -> Decimal:
        """Calculate percentage of profitable users."""
        return Decimal('68.5')  # Mock value

    async def _calculate_average_user_return(self) -> Decimal:
        """Calculate average user return percentage."""
        return Decimal('12.3')  # Mock value

    async def _count_total_positions(self) -> int:
        """Count total open positions."""
        try:
            result = await self.db.execute_query("SELECT COUNT(*) FROM positions")
            return result[0][0] if result else 0
        except Exception:
            return 0

    async def _count_users_in_profit(self) -> int:
        """Count users currently in profit."""
        return 68  # Mock value

    async def _count_users_in_loss(self) -> int:
        """Count users currently in loss."""
        return 32  # Mock value

    async def _calculate_system_uptime(self) -> float:
        """Calculate system uptime percentage."""
        return 99.8  # Mock value

    async def _calculate_websocket_uptime(self) -> float:
        """Calculate WebSocket uptime percentage."""
        return 99.5  # Mock value

    async def _count_system_errors(self, start: datetime, end: datetime) -> int:
        """Count system errors in period."""
        return 12  # Mock value

    async def _count_api_errors(self, start: datetime, end: datetime) -> int:
        """Count API errors in period."""
        return 8  # Mock value

    async def _count_database_errors(self, start: datetime, end: datetime) -> int:
        """Count database errors in period."""
        return 4  # Mock value

    async def _count_total_requests(self, start: datetime, end: datetime) -> int:
        """Count total requests in period."""
        return 5000  # Mock value

    async def _calculate_average_response_time(self, start: datetime, end: datetime) -> float:
        """Calculate average response time."""
        return 85.5  # Mock value in ms

    async def _calculate_database_performance(self) -> float:
        """Calculate database performance metrics."""
        return 12.3  # Mock value in ms

    async def _get_memory_usage(self) -> float:
        """Get current memory usage percentage."""
        return 45.2  # Mock value

    async def _get_cpu_usage(self) -> float:
        """Get current CPU usage percentage."""
        return 32.1  # Mock value

    async def _calculate_order_execution_latency(self) -> float:
        """Calculate average order execution latency."""
        return 95.5  # Mock value in ms

    async def _calculate_position_sync_latency(self) -> float:
        """Calculate position sync latency."""
        return 45.2  # Mock value in ms

    async def _calculate_orders_per_minute(self, start: datetime, end: datetime) -> float:
        """Calculate orders per minute."""
        return 2.5  # Mock value

    async def _calculate_notifications_per_minute(self, start: datetime, end: datetime) -> float:
        """Calculate notifications per minute."""
        return 5.8  # Mock value

    async def _calculate_copy_trading_efficiency(self) -> float:
        """Calculate copy trading efficiency."""
        return 92.3  # Mock value

    async def _calculate_resource_efficiency(self) -> float:
        """Calculate resource efficiency."""
        return 88.7  # Mock value

    async def _store_metrics_snapshot(self, metrics: Dict[str, Any]) -> bool:
        """Store metrics snapshot for historical tracking."""
        try:
            # This would store metrics in a time-series database or metrics table
            # For now, just log the metrics
            logger.info("Business metrics snapshot", metrics=metrics)
            return True
        except Exception as e:
            logger.error("Failed to store metrics snapshot", error=str(e))
            return False

    async def get_metrics_dashboard_data(self) -> Dict[str, Any]:
        """Get formatted metrics data for dashboard display."""
        try:
            all_metrics = await self.collect_all_metrics()

            # Create dashboard-friendly summary
            dashboard_data = {
                'summary': {
                    'system_health': 'healthy',
                    'active_users': all_metrics.get('user_metrics', {}).get('user_activity', {}).get('active_users_24h', 0),
                    'success_rate': all_metrics.get('trading_metrics', {}).get('trade_execution', {}).get('success_rate_percent', 0),
                    'total_pnl': all_metrics.get('financial_metrics', {}).get('pnl_performance', {}).get('total_pnl_usd', 0)
                },
                'alerts': await self._generate_metric_alerts(all_metrics),
                'trends': await self._calculate_metric_trends(),
                'detailed_metrics': all_metrics
            }

            return dashboard_data

        except Exception as e:
            logger.error("Dashboard data generation failed", error=str(e))
            return {}

    async def _generate_metric_alerts(self, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate alerts based on metric thresholds."""
        alerts = []

        try:
            # Check trading success rate
            success_rate = metrics.get('trading_metrics', {}).get('trade_execution', {}).get('success_rate_percent', 100)
            if success_rate < 90:
                alerts.append({
                    'type': 'warning',
                    'title': 'Low Trading Success Rate',
                    'message': f'Trading success rate is {success_rate}%, below 90% threshold',
                    'metric': 'trading_success_rate',
                    'value': success_rate
                })

            # Check error rate
            error_rate = metrics.get('system_metrics', {}).get('error_rates', {}).get('error_rate_percent', 0)
            if error_rate > 5:
                alerts.append({
                    'type': 'critical',
                    'title': 'High Error Rate',
                    'message': f'System error rate is {error_rate}%, above 5% threshold',
                    'metric': 'error_rate',
                    'value': error_rate
                })

            # Check system availability
            availability = metrics.get('system_metrics', {}).get('availability', {}).get('overall_availability_percent', 100)
            if availability < 99:
                alerts.append({
                    'type': 'warning',
                    'title': 'System Availability Low',
                    'message': f'System availability is {availability}%, below 99% target',
                    'metric': 'availability',
                    'value': availability
                })

        except Exception as e:
            logger.error("Alert generation failed", error=str(e))

        return alerts

    async def _calculate_metric_trends(self) -> Dict[str, Any]:
        """Calculate metric trends for dashboard."""
        # This would calculate trends from historical data
        # For now, return mock trend data
        return {
            'user_growth': '+15%',
            'trading_volume': '+8%',
            'success_rate': '+2%',
            'system_performance': '+5%'
        }