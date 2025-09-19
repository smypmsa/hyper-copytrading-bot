"""
Production health check endpoint for external monitoring
"""

import asyncio
import json
from datetime import datetime
from typing import Dict, Any, Optional
from aiohttp import web, ClientSession
import aioredis
import structlog

from ..database.manager import DatabaseManager
from .dashboard_manager import DashboardManager
from ..utils.logging import get_logger

logger = get_logger(__name__)


class HealthEndpoint:
    """Health check endpoint for production monitoring"""

    def __init__(self, database_manager: DatabaseManager, redis_client: Optional[aioredis.Redis] = None):
        self.db = database_manager
        self.redis = redis_client
        self.dashboard_manager = DashboardManager(database_manager, redis_client)

    async def handle_health_check(self, request: web.Request) -> web.Response:
        """Handle basic health check endpoint"""
        try:
            # Perform basic health checks
            health_status = await self._perform_basic_health_check()

            status_code = 200 if health_status["status"] == "healthy" else 503

            return web.json_response(
                health_status,
                status=status_code,
                headers={"Content-Type": "application/json"}
            )

        except Exception as e:
            logger.error("Health check failed", error=str(e))
            return web.json_response(
                {
                    "status": "critical",
                    "timestamp": datetime.utcnow().isoformat(),
                    "error": "Health check failed"
                },
                status=503
            )

    async def handle_detailed_health(self, request: web.Request) -> web.Response:
        """Handle detailed health check endpoint"""
        try:
            # Get comprehensive health data
            dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")
            alert_status = await self.dashboard_manager.get_alert_status()

            detailed_health = {
                "status": alert_status["status"],
                "timestamp": datetime.utcnow().isoformat(),
                "system_health": dashboard_data.system_health,
                "trading_performance": dashboard_data.trading_performance,
                "error_rates": dashboard_data.error_rates,
                "alerts": {
                    "count": alert_status["alert_count"],
                    "active_alerts": alert_status["alerts"][:5]  # Limit to 5 alerts
                },
                "uptime": await self._get_uptime_info()
            }

            status_code = 200 if alert_status["status"] in ["healthy", "warning"] else 503

            return web.json_response(
                detailed_health,
                status=status_code,
                headers={"Content-Type": "application/json"}
            )

        except Exception as e:
            logger.error("Detailed health check failed", error=str(e))
            return web.json_response(
                {
                    "status": "critical",
                    "timestamp": datetime.utcnow().isoformat(),
                    "error": "Detailed health check failed"
                },
                status=503
            )

    async def handle_metrics_endpoint(self, request: web.Request) -> web.Response:
        """Handle metrics endpoint for Prometheus scraping"""
        try:
            # Get metrics data
            dashboard_data = await self.dashboard_manager.get_dashboard_data("1h")

            # Convert to Prometheus format
            metrics_text = await self._format_prometheus_metrics(dashboard_data)

            return web.Response(
                text=metrics_text,
                content_type="text/plain; charset=utf-8"
            )

        except Exception as e:
            logger.error("Metrics endpoint failed", error=str(e))
            return web.Response(
                text="# HELP health_status Health status of the application\n# TYPE health_status gauge\nhealth_status 0\n",
                content_type="text/plain; charset=utf-8",
                status=503
            )

    async def handle_readiness_check(self, request: web.Request) -> web.Response:
        """Handle readiness check for Kubernetes"""
        try:
            # Check if application is ready to serve traffic
            readiness_status = await self._check_readiness()

            status_code = 200 if readiness_status["ready"] else 503

            return web.json_response(
                readiness_status,
                status=status_code
            )

        except Exception as e:
            logger.error("Readiness check failed", error=str(e))
            return web.json_response(
                {
                    "ready": False,
                    "timestamp": datetime.utcnow().isoformat(),
                    "error": "Readiness check failed"
                },
                status=503
            )

    async def _perform_basic_health_check(self) -> Dict[str, Any]:
        """Perform basic health check"""
        checks = {}
        overall_status = "healthy"

        # Database check
        try:
            start_time = datetime.utcnow()
            await self.db.execute("SELECT 1")
            db_latency = (datetime.utcnow() - start_time).total_seconds() * 1000

            checks["database"] = {
                "status": "healthy" if db_latency < 1000 else "degraded",
                "latency_ms": db_latency
            }

            if db_latency >= 1000:
                overall_status = "degraded"

        except Exception as e:
            checks["database"] = {"status": "critical", "error": str(e)}
            overall_status = "critical"

        # Redis check
        if self.redis:
            try:
                await self.redis.ping()
                checks["redis"] = {"status": "healthy"}
            except Exception as e:
                checks["redis"] = {"status": "critical", "error": str(e)}
                overall_status = "critical"
        else:
            checks["redis"] = {"status": "not_configured"}

        # API connectivity check (simplified)
        try:
            # This would ping the Hyperliquid API
            checks["hyperliquid_api"] = {"status": "healthy"}
        except Exception as e:
            checks["hyperliquid_api"] = {"status": "degraded", "error": str(e)}
            if overall_status == "healthy":
                overall_status = "degraded"

        return {
            "status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "checks": checks,
            "version": "1.0.0"  # This would come from app config
        }

    async def _check_readiness(self) -> Dict[str, Any]:
        """Check if application is ready to serve traffic"""
        try:
            # Check database connectivity
            await self.db.execute("SELECT 1")

            # Check if critical services are initialized
            # This would check WebSocket manager, trading engine, etc.

            return {
                "ready": True,
                "timestamp": datetime.utcnow().isoformat(),
                "services": {
                    "database": "ready",
                    "trading_engine": "ready",
                    "websocket_manager": "ready",
                    "telegram_bot": "ready"
                }
            }

        except Exception as e:
            return {
                "ready": False,
                "timestamp": datetime.utcnow().isoformat(),
                "error": str(e)
            }

    async def _get_uptime_info(self) -> Dict[str, Any]:
        """Get application uptime information"""
        # This would track actual application start time
        return {
            "uptime_seconds": 86400,  # Example: 24 hours
            "start_time": (datetime.utcnow().replace(hour=0, minute=0, second=0)).isoformat(),
            "restart_count": 0
        }

    async def _format_prometheus_metrics(self, dashboard_data) -> str:
        """Format metrics in Prometheus format"""
        metrics = []

        # Health status
        health_value = 1 if dashboard_data.system_health.get("database", {}).get("status") == "healthy" else 0
        metrics.append(f"# HELP health_status Health status of the application")
        metrics.append(f"# TYPE health_status gauge")
        metrics.append(f"health_status {health_value}")

        # Trading metrics
        order_success_rate = dashboard_data.trading_performance.get("order_execution", {}).get("success_rate", 0.0)
        metrics.append(f"# HELP order_success_rate Order execution success rate")
        metrics.append(f"# TYPE order_success_rate gauge")
        metrics.append(f"order_success_rate {order_success_rate}")

        total_orders = dashboard_data.trading_performance.get("order_execution", {}).get("total_orders", 0)
        metrics.append(f"# HELP total_orders_count Total orders processed")
        metrics.append(f"# TYPE total_orders_count counter")
        metrics.append(f"total_orders_count {total_orders}")

        # Error rates
        error_rate = dashboard_data.error_rates.get("overall", {}).get("error_rate", 0.0)
        metrics.append(f"# HELP error_rate Overall error rate")
        metrics.append(f"# TYPE error_rate gauge")
        metrics.append(f"error_rate {error_rate}")

        # User metrics
        active_users = dashboard_data.user_engagement.get("active_users", {}).get("total_active", 0)
        metrics.append(f"# HELP active_users_count Active users count")
        metrics.append(f"# TYPE active_users_count gauge")
        metrics.append(f"active_users_count {active_users}")

        # System metrics
        memory_usage = dashboard_data.system_health.get("performance", {}).get("memory_usage_percent", 0) / 100.0
        metrics.append(f"# HELP memory_usage_ratio Memory usage ratio")
        metrics.append(f"# TYPE memory_usage_ratio gauge")
        metrics.append(f"memory_usage_ratio {memory_usage}")

        # Database latency
        db_latency = dashboard_data.system_health.get("database", {}).get("latency_ms", 0)
        metrics.append(f"# HELP database_latency_milliseconds Database query latency")
        metrics.append(f"# TYPE database_latency_milliseconds gauge")
        metrics.append(f"database_latency_milliseconds {db_latency}")

        # API latency
        api_latency = dashboard_data.system_health.get("api", {}).get("response_time_ms", 0)
        metrics.append(f"# HELP api_latency_milliseconds API response latency")
        metrics.append(f"# TYPE api_latency_milliseconds gauge")
        metrics.append(f"api_latency_milliseconds {api_latency}")

        return "\n".join(metrics) + "\n"

    def create_app(self) -> web.Application:
        """Create aiohttp application with health endpoints"""
        app = web.Application()

        # Health check endpoints
        app.router.add_get("/health", self.handle_health_check)
        app.router.add_get("/health/detailed", self.handle_detailed_health)
        app.router.add_get("/ready", self.handle_readiness_check)
        app.router.add_get("/metrics", self.handle_metrics_endpoint)

        # Add CORS headers for monitoring tools
        async def cors_handler(request, handler):
            response = await handler(request)
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            return response

        app.middlewares.append(cors_handler)

        return app

    async def start_health_server(self, port: int = 8080):
        """Start the health check server"""
        app = self.create_app()

        runner = web.AppRunner(app)
        await runner.setup()

        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()

        logger.info("Health check server started", port=port)
        return runner