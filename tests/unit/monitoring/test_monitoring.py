"""
Tests for monitoring and alerting system.
"""

import pytest

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from monitoring.health import HealthChecker, HealthMonitor
from monitoring.metrics import (
    MetricsCollector,
)
from monitoring.alerts import AlertManager, Alert, AlertSeverity, AlertStatus


class TestHealthMonitor:
    """Test health monitoring system"""

    @pytest.fixture
    def health_monitor(self):
        """Create HealthMonitor instance"""
        return HealthMonitor()

    @pytest.fixture
    def health_checker(self):
        """Create HealthChecker instance"""
        return HealthChecker()

    @pytest.mark.asyncio
    async def test_health_check_registration(self, health_monitor):
        """Test registering health checks"""

        async def mock_check():
            return {"status": "healthy", "response_time": 100}

        health_monitor.register_health_check("test_service", mock_check)
        assert "test_service" in health_monitor.health_checks

    @pytest.mark.asyncio
    async def test_service_health_check(self, health_monitor):
        """Test individual service health check"""

        async def healthy_service():
            return {"status": "healthy", "latency": 50}

        async def unhealthy_service():
            return {"status": "unhealthy", "error": "Connection failed"}

        health_monitor.register_health_check("healthy_service", healthy_service)
        health_monitor.register_health_check("unhealthy_service", unhealthy_service)

        result = await health_monitor.check_all_services()

        assert result["overall_status"] == "unhealthy"  # One service is unhealthy
        assert "healthy_service" in result["services"]
        assert "unhealthy_service" in result["services"]
        assert result["services"]["healthy_service"]["status"] == "healthy"
        assert result["services"]["unhealthy_service"]["status"] == "unhealthy"

    @pytest.mark.asyncio
    async def test_health_check_exception_handling(self, health_monitor):
        """Test handling of exceptions in health checks"""

        async def failing_service():
            raise Exception("Service crashed")

        health_monitor.register_health_check("failing_service", failing_service)

        result = await health_monitor.check_all_services()

        assert result["overall_status"] == "unhealthy"
        assert result["services"]["failing_service"]["status"] == "unhealthy"
        assert (
            "Service crashed" in result["services"]["failing_service"]["error_message"]
        )

    @pytest.mark.asyncio
    async def test_health_history_tracking(self, health_monitor):
        """Test health history tracking"""

        async def test_service():
            return {"status": "healthy"}

        health_monitor.register_health_check("test_service", test_service)

        # Run checks multiple times
        for _ in range(3):
            await health_monitor.check_all_services()

        history = await health_monitor.get_service_health_history(
            "test_service", hours=1
        )
        assert len(history) == 3

    @pytest.mark.asyncio
    async def test_service_metrics_calculation(self, health_monitor):
        """Test service metrics calculation"""
        call_count = 0

        async def alternating_service():
            nonlocal call_count
            call_count += 1
            if call_count % 2 == 0:
                return {"status": "unhealthy", "error": "Intermittent failure"}
            return {"status": "healthy"}

        health_monitor.register_health_check("alternating_service", alternating_service)

        # Run checks multiple times
        for _ in range(4):
            await health_monitor.check_all_services()

        metrics = await health_monitor.get_service_metrics(
            "alternating_service", hours=1
        )

        assert metrics["total_checks"] == 4
        assert metrics["failed_checks"] == 2
        assert metrics["uptime_percentage"] == 50.0


class TestMetricsCollector:
    """Test metrics collection system"""

    @pytest.fixture
    def metrics_collector(self):
        """Create MetricsCollector instance"""
        collector = MetricsCollector()
        collector.reset_metrics()  # Start fresh
        return collector

    def test_counter_metrics(self, metrics_collector):
        """Test counter metrics functionality"""
        metrics_collector.increment_counter("test_counter", 5)
        metrics_collector.increment_counter("test_counter", 3)

        summary = metrics_collector.get_metric_summary()
        assert "test_counter" in summary["counters"]
        assert summary["counters"]["test_counter"]["value"] == 8

    def test_gauge_metrics(self, metrics_collector):
        """Test gauge metrics functionality"""
        metrics_collector.set_gauge("test_gauge", 100)
        metrics_collector.increment_gauge("test_gauge", 50)

        summary = metrics_collector.get_metric_summary()
        assert "test_gauge" in summary["gauges"]
        assert summary["gauges"]["test_gauge"]["value"] == 150

    def test_histogram_metrics(self, metrics_collector):
        """Test histogram metrics functionality"""
        # Add observations
        for value in [10, 20, 30, 40, 50]:
            metrics_collector.observe_histogram("test_histogram", value)

        summary = metrics_collector.get_metric_summary()
        histogram_data = summary["histograms"]["test_histogram"]

        assert histogram_data["stats"]["count"] == 5
        assert histogram_data["stats"]["avg"] == 30
        assert histogram_data["stats"]["min"] == 10
        assert histogram_data["stats"]["max"] == 50

    def test_metrics_with_tags(self, metrics_collector):
        """Test metrics with tags"""
        tags = {"service": "api", "endpoint": "/orders"}
        metrics_collector.increment_counter("requests_total", 1, tags)

        summary = metrics_collector.get_metric_summary()
        counter_key = "requests_total[endpoint=/orders,service=api]"
        assert counter_key in summary["counters"]

    def test_operation_timer(self, metrics_collector):
        """Test operation timer context manager"""
        with metrics_collector.time_operation("test_operation"):
            # Simulate some work
            import time

            time.sleep(0.01)

        summary = metrics_collector.get_metric_summary()
        assert "test_operation" in summary["histograms"]
        assert summary["histograms"]["test_operation"]["stats"]["count"] == 1

    def test_trading_metrics_summary(self, metrics_collector):
        """Test trading-specific metrics summary"""
        # Simulate some trading activity
        metrics_collector.increment_counter("orders_total", 10)
        metrics_collector.increment_counter("orders_successful", 8)
        metrics_collector.increment_counter("orders_failed", 2)
        metrics_collector.set_gauge("account_balance", 5000)
        metrics_collector.observe_histogram("order_execution_time_ms", 150)

        trading_metrics = metrics_collector.get_trading_metrics()

        assert trading_metrics["order_execution"]["total_orders"] == 10
        assert trading_metrics["order_execution"]["success_rate_percentage"] == 80
        assert trading_metrics["portfolio"]["account_balance"] == 5000

    def test_prometheus_export(self, metrics_collector):
        """Test Prometheus format export"""
        metrics_collector.increment_counter("test_counter", 42)
        metrics_collector.set_gauge("test_gauge", 3.14)

        prometheus_output = metrics_collector.export_prometheus_format()

        assert "# TYPE test_counter counter" in prometheus_output
        assert "test_counter 42" in prometheus_output
        assert "# TYPE test_gauge gauge" in prometheus_output
        assert "test_gauge 3.14" in prometheus_output

    def test_metric_history(self, metrics_collector):
        """Test metric history tracking"""
        # Add multiple observations
        for i in range(5):
            metrics_collector.increment_counter("test_counter")

        history = metrics_collector.get_metric_history("test_counter", hours=1)
        assert len(history) == 5


class TestAlertManager:
    """Test alert management system"""

    @pytest.fixture
    def alert_manager(self):
        """Create AlertManager instance"""
        return AlertManager()

    @pytest.mark.asyncio
    async def test_create_alert(self, alert_manager):
        """Test creating alerts"""
        alert = await alert_manager.create_alert(
            title="Test Alert",
            description="This is a test alert",
            severity=AlertSeverity.HIGH,
            source="test",
            tags=["testing"],
        )

        assert alert.title == "Test Alert"
        assert alert.severity == AlertSeverity.HIGH
        assert alert.status == AlertStatus.ACTIVE
        assert "testing" in alert.tags
        assert alert.id in alert_manager.active_alerts

    @pytest.mark.asyncio
    async def test_resolve_alert(self, alert_manager):
        """Test resolving alerts"""
        alert = await alert_manager.create_alert(
            title="Test Alert",
            description="Test description",
            severity=AlertSeverity.MEDIUM,
        )

        alert_id = alert.id
        assert alert_id in alert_manager.active_alerts

        success = await alert_manager.resolve_alert(alert_id)
        assert success is True
        assert alert_id not in alert_manager.active_alerts
        assert alert.status == AlertStatus.RESOLVED

    @pytest.mark.asyncio
    async def test_resolve_nonexistent_alert(self, alert_manager):
        """Test resolving non-existent alert"""
        success = await alert_manager.resolve_alert("nonexistent_alert_id")
        assert success is False

    def test_get_active_alerts(self, alert_manager):
        """Test getting active alerts"""
        # Start with no alerts
        active_alerts = alert_manager.get_active_alerts()
        assert len(active_alerts) == 0

    def test_alert_to_dict(self, alert_manager):
        """Test alert dictionary conversion"""
        alert = Alert(
            id="test_id",
            title="Test Alert",
            description="Test description",
            severity=AlertSeverity.HIGH,
            source="test",
            tags=["tag1", "tag2"],
        )

        alert_dict = alert.to_dict()

        assert alert_dict["id"] == "test_id"
        assert alert_dict["title"] == "Test Alert"
        assert alert_dict["severity"] == "high"
        assert alert_dict["tags"] == ["tag1", "tag2"]

    @pytest.mark.asyncio
    async def test_multiple_alerts_management(self, alert_manager):
        """Test managing multiple alerts"""
        # Create multiple alerts
        alert1 = await alert_manager.create_alert(
            "Alert 1", "Description 1", AlertSeverity.HIGH
        )
        alert2 = await alert_manager.create_alert(
            "Alert 2", "Description 2", AlertSeverity.CRITICAL
        )
        alert3 = await alert_manager.create_alert(
            "Alert 3", "Description 3", AlertSeverity.LOW
        )

        # Check we have 3 active alerts
        active_alerts = alert_manager.get_active_alerts()
        assert len(active_alerts) == 3

        # Resolve one alert
        await alert_manager.resolve_alert(alert1.id)
        active_alerts = alert_manager.get_active_alerts()
        assert len(active_alerts) == 2

        # Check alert history
        assert len(alert_manager.alert_history) == 3


class TestIntegratedMonitoring:
    """Test integrated monitoring functionality"""

    @pytest.fixture
    def monitoring_components(self):
        """Create integrated monitoring components"""
        return {
            "health_checker": HealthChecker(),
            "metrics_collector": MetricsCollector(),
            "alert_manager": AlertManager(),
        }

    @pytest.mark.asyncio
    async def test_monitoring_integration(self, monitoring_components):
        """Test integration between monitoring components"""
        health_checker = monitoring_components["health_checker"]
        metrics_collector = monitoring_components["metrics_collector"]
        alert_manager = monitoring_components["alert_manager"]

        # Simulate monitoring workflow
        # 1. Check health
        health_result = await health_checker.check_all_services()

        # 2. Record metrics based on health
        if health_result["overall_status"] == "healthy":
            metrics_collector.increment_counter("health_checks_passed")
        else:
            metrics_collector.increment_counter("health_checks_failed")

        # 3. Create alert if needed
        if health_result["overall_status"] != "healthy":
            await alert_manager.create_alert(
                title="Health Check Failed",
                description="System health check indicates unhealthy state",
                severity=AlertSeverity.HIGH,
                source="health_monitor",
            )

        # Verify the workflow worked
        assert len(alert_manager.active_alerts) == 0  # Should be healthy by default

        summary = metrics_collector.get_metric_summary()
        assert "health_checks_passed" in summary["counters"]

    @pytest.mark.asyncio
    async def test_monitoring_performance_impact(self, monitoring_components):
        """Test that monitoring doesn't significantly impact performance"""
        import time

        metrics_collector = monitoring_components["metrics_collector"]

        # Measure time for a batch of metric operations
        start_time = time.time()

        for i in range(1000):
            metrics_collector.increment_counter("performance_test")
            metrics_collector.observe_histogram("test_histogram", i)

        end_time = time.time()
        duration = (end_time - start_time) * 1000  # Convert to milliseconds

        # Should complete 1000 operations in less than 100ms
        assert duration < 100, (
            f"Monitoring operations took {duration}ms, which is too slow"
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
