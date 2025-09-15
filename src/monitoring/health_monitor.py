"""
Comprehensive health monitoring and alerting system.
"""

import asyncio
from typing import Dict, List, Any, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import structlog
from enum import Enum

logger = structlog.get_logger()


class AlertSeverity(Enum):
    """Alert severity levels"""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class HealthCheck:
    """Health check configuration"""

    name: str
    check_function: Callable
    interval_seconds: int = 60
    timeout_seconds: int = 30
    max_failures: int = 3
    enabled: bool = True
    last_check: Optional[datetime] = None
    consecutive_failures: int = 0
    last_error: Optional[str] = None


@dataclass
class Alert:
    """Alert data structure"""

    id: str
    timestamp: datetime
    severity: AlertSeverity
    component: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    resolved: bool = False
    resolved_at: Optional[datetime] = None


class HealthMonitor:
    """
    Comprehensive system health monitoring with alerting capabilities.
    """

    def __init__(self, alert_handlers: List[Callable] = None):
        self.health_checks: Dict[str, HealthCheck] = {}
        self.alerts: List[Alert] = []
        self.alert_handlers = alert_handlers or []
        self.running = False
        self.stats = {
            "total_checks": 0,
            "successful_checks": 0,
            "failed_checks": 0,
            "alerts_sent": 0,
            "uptime_start": datetime.utcnow(),
        }

    def add_health_check(self, check: HealthCheck):
        """Add a health check to monitor"""
        self.health_checks[check.name] = check
        logger.info(
            "Health check added", name=check.name, interval=check.interval_seconds
        )

    def add_alert_handler(self, handler: Callable):
        """Add alert handler function"""
        self.alert_handlers.append(handler)
        logger.info("Alert handler added")

    async def start(self):
        """Start health monitoring"""
        if self.running:
            return

        self.running = True
        self.stats["uptime_start"] = datetime.utcnow()

        logger.info("Starting health monitoring", checks=len(self.health_checks))

        # Start health check tasks
        tasks = []
        for check in self.health_checks.values():
            if check.enabled:
                task = asyncio.create_task(self._run_health_check(check))
                tasks.append(task)

        # Start alert cleanup task
        tasks.append(asyncio.create_task(self._cleanup_old_alerts()))

        try:
            await asyncio.gather(*tasks, return_exceptions=True)
        except Exception as e:
            logger.error("Health monitor error", error=str(e))
        finally:
            self.running = False

    async def stop(self):
        """Stop health monitoring"""
        self.running = False
        logger.info("Health monitoring stopped")

    async def _run_health_check(self, check: HealthCheck):
        """Run a single health check continuously"""
        while self.running:
            try:
                await self._execute_health_check(check)
                await asyncio.sleep(check.interval_seconds)

            except Exception as e:
                logger.error("Health check loop error", check=check.name, error=str(e))
                await asyncio.sleep(check.interval_seconds)

    async def _execute_health_check(self, check: HealthCheck):
        """Execute a single health check"""
        self.stats["total_checks"] += 1
        check.last_check = datetime.utcnow()

        try:
            # Run the check with timeout
            result = await asyncio.wait_for(
                check.check_function(), timeout=check.timeout_seconds
            )

            if result is True or (
                isinstance(result, dict) and result.get("healthy", False)
            ):
                # Check passed
                self.stats["successful_checks"] += 1

                # Reset failure count
                if check.consecutive_failures > 0:
                    await self._handle_recovery(check)

                check.consecutive_failures = 0
                check.last_error = None

                logger.debug("Health check passed", check=check.name)

            else:
                # Check failed
                await self._handle_failure(check, "Check returned unhealthy status")

        except asyncio.TimeoutError:
            await self._handle_failure(
                check, f"Check timed out after {check.timeout_seconds}s"
            )

        except Exception as e:
            await self._handle_failure(check, str(e))

    async def _handle_failure(self, check: HealthCheck, error: str):
        """Handle health check failure"""
        self.stats["failed_checks"] += 1
        check.consecutive_failures += 1
        check.last_error = error

        logger.warning(
            "Health check failed",
            check=check.name,
            consecutive_failures=check.consecutive_failures,
            error=error,
        )

        # Send alert if threshold reached
        if check.consecutive_failures >= check.max_failures:
            severity = (
                AlertSeverity.ERROR
                if check.consecutive_failures == check.max_failures
                else AlertSeverity.CRITICAL
            )

            await self._send_alert(
                severity=severity,
                component=check.name,
                message=f"Health check failing: {error}",
                details={
                    "consecutive_failures": check.consecutive_failures,
                    "max_failures": check.max_failures,
                    "last_error": error,
                    "check_interval": check.interval_seconds,
                },
            )

    async def _handle_recovery(self, check: HealthCheck):
        """Handle health check recovery"""
        logger.info(
            "Health check recovered",
            check=check.name,
            previous_failures=check.consecutive_failures,
        )

        # Send recovery alert
        await self._send_alert(
            severity=AlertSeverity.INFO,
            component=check.name,
            message=f"Health check recovered after {check.consecutive_failures} failures",
            details={
                "previous_failures": check.consecutive_failures,
                "recovery_time": datetime.utcnow().isoformat(),
            },
        )

    async def _send_alert(
        self,
        severity: AlertSeverity,
        component: str,
        message: str,
        details: Dict[str, Any] = None,
    ):
        """Send alert through all handlers"""
        alert = Alert(
            id=f"{component}_{datetime.utcnow().timestamp()}",
            timestamp=datetime.utcnow(),
            severity=severity,
            component=component,
            message=message,
            details=details or {},
        )

        self.alerts.append(alert)
        self.stats["alerts_sent"] += 1

        logger.info(
            "Alert sent", severity=severity.value, component=component, message=message
        )

        # Call alert handlers
        for handler in self.alert_handlers:
            try:
                await handler(alert)
            except Exception as e:
                logger.error("Alert handler failed", handler=str(handler), error=str(e))

    async def _cleanup_old_alerts(self):
        """Clean up old resolved alerts"""
        while self.running:
            try:
                await asyncio.sleep(3600)  # Run every hour

                cutoff_time = datetime.utcnow() - timedelta(days=7)

                initial_count = len(self.alerts)
                self.alerts = [
                    alert
                    for alert in self.alerts
                    if not (
                        alert.resolved
                        and alert.resolved_at
                        and alert.resolved_at < cutoff_time
                    )
                ]

                cleaned_count = initial_count - len(self.alerts)
                if cleaned_count > 0:
                    logger.info("Old alerts cleaned up", count=cleaned_count)

            except Exception as e:
                logger.error("Alert cleanup error", error=str(e))

    def get_health_status(self) -> Dict[str, Any]:
        """Get current health status"""
        now = datetime.utcnow()
        uptime_seconds = (now - self.stats["uptime_start"]).total_seconds()

        # Calculate overall health
        failing_checks = [
            check
            for check in self.health_checks.values()
            if check.consecutive_failures >= check.max_failures
        ]

        overall_status = "healthy"
        if failing_checks:
            if len(failing_checks) == len(self.health_checks):
                overall_status = "critical"
            else:
                overall_status = "degraded"

        # Recent alerts
        recent_alerts = [
            alert
            for alert in self.alerts
            if not alert.resolved and alert.timestamp > (now - timedelta(hours=1))
        ]

        return {
            "overall_status": overall_status,
            "uptime_seconds": uptime_seconds,
            "running": self.running,
            "health_checks": {
                "total": len(self.health_checks),
                "enabled": len([c for c in self.health_checks.values() if c.enabled]),
                "failing": len(failing_checks),
                "failing_checks": [c.name for c in failing_checks],
            },
            "stats": self.stats.copy(),
            "success_rate": self.stats["successful_checks"]
            / max(self.stats["total_checks"], 1),
            "recent_alerts": len(recent_alerts),
            "total_alerts": len(self.alerts),
            "unresolved_alerts": len([a for a in self.alerts if not a.resolved]),
        }

    def get_check_details(self) -> Dict[str, Dict[str, Any]]:
        """Get detailed status of all health checks"""
        details = {}

        for name, check in self.health_checks.items():
            details[name] = {
                "name": name,
                "enabled": check.enabled,
                "interval_seconds": check.interval_seconds,
                "timeout_seconds": check.timeout_seconds,
                "max_failures": check.max_failures,
                "consecutive_failures": check.consecutive_failures,
                "last_check": (
                    check.last_check.isoformat() if check.last_check else None
                ),
                "last_error": check.last_error,
                "status": (
                    "failing"
                    if check.consecutive_failures >= check.max_failures
                    else "healthy"
                ),
            }

        return details

    def get_recent_alerts(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent alerts"""
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)

        recent_alerts = [
            alert for alert in self.alerts if alert.timestamp > cutoff_time
        ]

        return [
            {
                "id": alert.id,
                "timestamp": alert.timestamp.isoformat(),
                "severity": alert.severity.value,
                "component": alert.component,
                "message": alert.message,
                "details": alert.details,
                "resolved": alert.resolved,
                "resolved_at": (
                    alert.resolved_at.isoformat() if alert.resolved_at else None
                ),
            }
            for alert in sorted(recent_alerts, key=lambda a: a.timestamp, reverse=True)
        ]

    async def resolve_alert(self, alert_id: str) -> bool:
        """Mark an alert as resolved"""
        for alert in self.alerts:
            if alert.id == alert_id and not alert.resolved:
                alert.resolved = True
                alert.resolved_at = datetime.utcnow()
                logger.info("Alert resolved", alert_id=alert_id)
                return True

        return False

    async def test_all_checks(self) -> Dict[str, Any]:
        """Test all health checks once"""
        results = {}

        for name, check in self.health_checks.items():
            if not check.enabled:
                results[name] = {"status": "disabled"}
                continue

            try:
                start_time = datetime.utcnow()
                result = await asyncio.wait_for(
                    check.check_function(), timeout=check.timeout_seconds
                )
                duration = (datetime.utcnow() - start_time).total_seconds()

                results[name] = {
                    "status": (
                        "healthy"
                        if result is True
                        or (isinstance(result, dict) and result.get("healthy", False))
                        else "unhealthy"
                    ),
                    "duration_seconds": duration,
                    "result": result,
                }

            except asyncio.TimeoutError:
                results[name] = {
                    "status": "timeout",
                    "duration_seconds": check.timeout_seconds,
                    "error": f"Timed out after {check.timeout_seconds}s",
                }

            except Exception as e:
                results[name] = {"status": "error", "error": str(e)}

        return results


# Common health check functions
async def check_database_connection(db_manager) -> bool:
    """Check database connectivity"""
    try:
        stats = await db_manager.get_database_stats()
        return bool(stats)
    except Exception:
        return False


async def check_hyperliquid_api(client) -> Dict[str, Any]:
    """Check Hyperliquid API connectivity"""
    try:
        connection_ok = await client.test_connection()
        if connection_ok:
            # Try to get market data for BTC
            market_data = await client.get_market_data("BTC")
            return {
                "healthy": True,
                "btc_price": market_data.get("markPx"),
                "response_time_ms": 100,  # Could measure actual response time
            }
        else:
            return {"healthy": False, "error": "Connection test failed"}
    except Exception as e:
        return {"healthy": False, "error": str(e)}


async def check_websocket_connection(ws_manager) -> Dict[str, Any]:
    """Check WebSocket connection status"""
    try:
        status = ws_manager.get_subscription_status()
        return {
            "healthy": status["connected"] and status["running"],
            "connected": status["connected"],
            "running": status["running"],
            "subscriptions": status["total_subscriptions"],
            "reconnect_count": status.get("reconnect_count", 0),
        }
    except Exception as e:
        return {"healthy": False, "error": str(e)}


async def check_order_executor_health(executor) -> Dict[str, Any]:
    """Check order executor health"""
    try:
        stats = executor.get_execution_stats()

        # Consider unhealthy if error rate is too high
        error_rate = stats["failed_orders"] / max(stats["total_orders"], 1)
        healthy = error_rate < 0.5  # Less than 50% failure rate

        return {
            "healthy": healthy,
            "total_orders": stats["total_orders"],
            "success_rate": stats["success_rate"],
            "average_latency_ms": stats["average_latency_ms"],
            "rate_limiter_status": stats.get("rate_limiter", {}),
        }
    except Exception as e:
        return {"healthy": False, "error": str(e)}
