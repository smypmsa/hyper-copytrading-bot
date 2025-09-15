"""
Comprehensive health checker and monitoring system.
"""

import asyncio
import time
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import structlog

logger = structlog.get_logger()


@dataclass
class HealthStatus:
    """Health status for a service"""

    service_name: str
    status: str  # "healthy", "degraded", "unhealthy"
    latency_ms: float
    last_check: datetime
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    consecutive_failures: int = 0


@dataclass
class AlertConfig:
    """Alert configuration"""

    name: str
    condition: str  # "latency", "failure_rate", "consecutive_failures", "custom"
    threshold: float
    duration_minutes: int = 5
    notification_methods: List[str] = field(default_factory=lambda: ["log"])
    enabled: bool = True


class HealthMonitor:
    """Advanced health monitoring with alerting"""

    def __init__(self):
        self.health_checks: Dict[str, Callable] = {}
        self.health_history: Dict[str, List[HealthStatus]] = {}
        self.alert_configs: List[AlertConfig] = []
        self.active_alerts: Dict[str, datetime] = {}
        self.monitoring_enabled = False
        self.monitoring_task: Optional[asyncio.Task] = None
        self.check_interval = 30  # seconds

        # Default alert configurations
        self.alert_configs = [
            AlertConfig("High Latency", "latency", 1000, 5),  # >1s latency
            AlertConfig(
                "Service Down", "consecutive_failures", 3, 1
            ),  # 3 consecutive failures
            AlertConfig(
                "High Failure Rate", "failure_rate", 0.5, 10
            ),  # >50% failure rate over 10 min
        ]

    def register_health_check(self, service_name: str, check_function: Callable):
        """Register a health check function for a service"""
        self.health_checks[service_name] = check_function
        self.health_history[service_name] = []
        logger.info("Health check registered", service=service_name)

    async def start_monitoring(self):
        """Start continuous health monitoring"""
        if self.monitoring_enabled:
            logger.warning("Monitoring already running")
            return

        self.monitoring_enabled = True
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())
        logger.info("Health monitoring started", interval=self.check_interval)

    async def stop_monitoring(self):
        """Stop health monitoring"""
        self.monitoring_enabled = False
        if self.monitoring_task and not self.monitoring_task.done():
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass
        logger.info("Health monitoring stopped")

    async def check_all_services(self) -> Dict[str, Any]:
        """Check health of all registered services"""
        results = {}
        overall_healthy = True

        for service_name, check_function in self.health_checks.items():
            try:
                start_time = time.time()
                result = await check_function()
                latency_ms = (time.time() - start_time) * 1000

                # Determine status based on result
                if isinstance(result, bool):
                    status = "healthy" if result else "unhealthy"
                    error_message = None if result else "Health check failed"
                    metadata = {}
                elif isinstance(result, dict):
                    status = result.get("status", "healthy")
                    error_message = result.get("error")
                    metadata = {
                        k: v for k, v in result.items() if k not in ["status", "error"]
                    }
                else:
                    status = "healthy"
                    error_message = None
                    metadata = {"result": str(result)}

                health_status = HealthStatus(
                    service_name=service_name,
                    status=status,
                    latency_ms=latency_ms,
                    last_check=datetime.utcnow(),
                    error_message=error_message,
                    metadata=metadata,
                    consecutive_failures=(
                        0
                        if status == "healthy"
                        else self._get_last_consecutive_failures(service_name) + 1
                    ),
                )

                results[service_name] = health_status
                self._record_health_status(health_status)

                if status != "healthy":
                    overall_healthy = False

                # Check for alerts
                await self._check_alerts(health_status)

            except Exception as e:
                logger.error("Health check failed", service=service_name, error=str(e))
                error_status = HealthStatus(
                    service_name=service_name,
                    status="unhealthy",
                    latency_ms=0,
                    last_check=datetime.utcnow(),
                    error_message=str(e),
                    consecutive_failures=self._get_last_consecutive_failures(
                        service_name
                    )
                    + 1,
                )
                results[service_name] = error_status
                self._record_health_status(error_status)
                overall_healthy = False

        return {
            "overall_status": "healthy" if overall_healthy else "unhealthy",
            "services": {name: status.__dict__ for name, status in results.items()},
            "timestamp": datetime.utcnow().isoformat(),
            "active_alerts": list(self.active_alerts.keys()),
        }

    async def get_service_health_history(
        self, service_name: str, hours: int = 24
    ) -> List[Dict[str, Any]]:
        """Get health history for a service"""
        if service_name not in self.health_history:
            return []

        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        recent_history = [
            status
            for status in self.health_history[service_name]
            if status.last_check >= cutoff_time
        ]

        return [status.__dict__ for status in recent_history]

    async def get_service_metrics(
        self, service_name: str, hours: int = 24
    ) -> Dict[str, Any]:
        """Get service metrics over time period"""
        history = await self.get_service_health_history(service_name, hours)

        if not history:
            return {
                "service_name": service_name,
                "uptime_percentage": 0,
                "average_latency_ms": 0,
                "total_checks": 0,
                "failed_checks": 0,
                "last_incident": None,
            }

        total_checks = len(history)
        healthy_checks = sum(1 for h in history if h["status"] == "healthy")
        failed_checks = total_checks - healthy_checks
        uptime_percentage = (healthy_checks / total_checks) * 100

        latencies = [h["latency_ms"] for h in history]
        average_latency = sum(latencies) / len(latencies) if latencies else 0

        # Find last incident
        last_incident = None
        for status in reversed(history):
            if status["status"] != "healthy":
                last_incident = status["last_check"]
                break

        return {
            "service_name": service_name,
            "uptime_percentage": uptime_percentage,
            "average_latency_ms": average_latency,
            "total_checks": total_checks,
            "failed_checks": failed_checks,
            "last_incident": last_incident,
        }

    def _record_health_status(self, status: HealthStatus):
        """Record health status in history"""
        if status.service_name not in self.health_history:
            self.health_history[status.service_name] = []

        self.health_history[status.service_name].append(status)

        # Keep only last 1000 entries per service
        if len(self.health_history[status.service_name]) > 1000:
            self.health_history[status.service_name] = self.health_history[
                status.service_name
            ][-1000:]

    def _get_last_consecutive_failures(self, service_name: str) -> int:
        """Get count of consecutive failures for a service"""
        if (
            service_name not in self.health_history
            or not self.health_history[service_name]
        ):
            return 0

        # Look at the most recent status
        last_status = self.health_history[service_name][-1]
        return last_status.consecutive_failures

    async def _check_alerts(self, health_status: HealthStatus):
        """Check if any alerts should be triggered"""
        for alert_config in self.alert_configs:
            if not alert_config.enabled:
                continue

            alert_key = f"{alert_config.name}:{health_status.service_name}"
            should_alert = False

            if alert_config.condition == "latency":
                should_alert = health_status.latency_ms > alert_config.threshold

            elif alert_config.condition == "consecutive_failures":
                should_alert = (
                    health_status.consecutive_failures >= alert_config.threshold
                )

            elif alert_config.condition == "failure_rate":
                # Calculate failure rate over duration
                cutoff_time = datetime.utcnow() - timedelta(
                    minutes=alert_config.duration_minutes
                )
                recent_statuses = [
                    s
                    for s in self.health_history[health_status.service_name]
                    if s.last_check >= cutoff_time
                ]
                if recent_statuses:
                    failed_count = sum(
                        1 for s in recent_statuses if s.status != "healthy"
                    )
                    failure_rate = failed_count / len(recent_statuses)
                    should_alert = failure_rate > alert_config.threshold

            if should_alert:
                if alert_key not in self.active_alerts:
                    self.active_alerts[alert_key] = datetime.utcnow()
                    await self._send_alert(alert_config, health_status)
            else:
                # Clear alert if conditions are no longer met
                if alert_key in self.active_alerts:
                    del self.active_alerts[alert_key]
                    await self._send_alert_cleared(alert_config, health_status)

    async def _send_alert(self, alert_config: AlertConfig, health_status: HealthStatus):
        """Send alert notification"""
        alert_message = (
            f"ALERT: {alert_config.name} - {health_status.service_name}\n"
            f"Status: {health_status.status}\n"
            f"Latency: {health_status.latency_ms:.2f}ms\n"
            f"Error: {health_status.error_message or 'None'}\n"
            f"Time: {health_status.last_check}"
        )

        for method in alert_config.notification_methods:
            if method == "log":
                logger.error(
                    "Health alert triggered",
                    alert=alert_config.name,
                    service=health_status.service_name,
                    status=health_status.status,
                    latency=health_status.latency_ms,
                    error=health_status.error_message,
                )

    async def _send_alert_cleared(
        self, alert_config: AlertConfig, health_status: HealthStatus
    ):
        """Send alert cleared notification"""
        logger.info(
            "Health alert cleared",
            alert=alert_config.name,
            service=health_status.service_name,
            status=health_status.status,
        )

    async def _monitoring_loop(self):
        """Main monitoring loop"""
        while self.monitoring_enabled:
            try:
                await self.check_all_services()
                await asyncio.sleep(self.check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in monitoring loop", error=str(e))
                await asyncio.sleep(5)  # Wait before retrying


class HealthChecker:
    """Legacy HealthChecker for backward compatibility"""

    def __init__(self):
        self.monitor = HealthMonitor()
        self.services = ["database", "hyperliquid_api", "websocket", "telegram_bot"]

        # Register default health checks
        self.monitor.register_health_check("database", self._check_database)
        self.monitor.register_health_check(
            "hyperliquid_api", self._check_hyperliquid_api
        )
        self.monitor.register_health_check("websocket", self._check_websocket)
        self.monitor.register_health_check("telegram_bot", self._check_telegram_bot)

    async def check_all_services(self) -> Dict[str, Any]:
        """Check health of all services"""
        return await self.monitor.check_all_services()

    async def _check_database(self) -> Dict[str, Any]:
        """Check database health"""
        # Simulate database check
        await asyncio.sleep(0.05)
        return {"status": "healthy", "connections": 5, "query_time_ms": 10}

    async def _check_hyperliquid_api(self) -> Dict[str, Any]:
        """Check Hyperliquid API health"""
        # Simulate API check
        await asyncio.sleep(0.1)
        return {"status": "healthy", "response_time_ms": 150}

    async def _check_websocket(self) -> Dict[str, Any]:
        """Check WebSocket health"""
        # Simulate WebSocket check
        await asyncio.sleep(0.02)
        return {"status": "healthy", "connected": True, "subscriptions": 3}

    async def _check_telegram_bot(self) -> Dict[str, Any]:
        """Check Telegram bot health"""
        # Simulate Telegram bot check
        await asyncio.sleep(0.03)
        return {"status": "healthy", "webhook_active": True}
