"""
Performance metrics collection and analysis.
"""

import asyncio
import time
import psutil
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
from collections import deque, defaultdict
import structlog

logger = structlog.get_logger()


@dataclass
class MetricPoint:
    """Single metric data point"""

    timestamp: datetime
    value: float
    tags: Dict[str, str] = None


class MetricsCollector:
    """
    Collect and analyze system and application metrics.
    """

    def __init__(self, retention_hours: int = 24):
        self.retention_hours = retention_hours
        self.metrics: Dict[str, deque] = defaultdict(lambda: deque())
        self.running = False
        self.collection_interval = 30  # seconds
        self.start_time = datetime.utcnow()

        # System process for monitoring
        self.process = psutil.Process()

    async def start(self):
        """Start metrics collection"""
        if self.running:
            return

        self.running = True
        self.start_time = datetime.utcnow()

        logger.info("Starting metrics collection", interval=self.collection_interval)

        # Start collection tasks
        tasks = [
            asyncio.create_task(self._collect_system_metrics()),
            asyncio.create_task(self._cleanup_old_metrics()),
        ]

        try:
            await asyncio.gather(*tasks, return_exceptions=True)
        except Exception as e:
            logger.error("Metrics collection error", error=str(e))
        finally:
            self.running = False

    async def stop(self):
        """Stop metrics collection"""
        self.running = False
        logger.info("Metrics collection stopped")

    def record_metric(self, name: str, value: float, tags: Dict[str, str] = None):
        """Record a custom metric"""
        point = MetricPoint(timestamp=datetime.utcnow(), value=value, tags=tags or {})

        self.metrics[name].append(point)
        self._cleanup_metric(name)

        logger.debug("Metric recorded", name=name, value=value, tags=tags)

    def record_counter(
        self, name: str, increment: int = 1, tags: Dict[str, str] = None
    ):
        """Record a counter metric"""
        # Get latest value or start at 0
        latest = self.get_latest_metric(name)
        current_value = latest["value"] if latest else 0

        self.record_metric(name, current_value + increment, tags)

    def record_timer(self, name: str, duration_ms: float, tags: Dict[str, str] = None):
        """Record a timer metric"""
        self.record_metric(f"{name}_duration_ms", duration_ms, tags)

    def record_gauge(self, name: str, value: float, tags: Dict[str, str] = None):
        """Record a gauge metric (current value)"""
        self.record_metric(name, value, tags)

    def get_latest_metric(self, name: str) -> Optional[Dict[str, Any]]:
        """Get the latest value for a metric"""
        if name not in self.metrics or not self.metrics[name]:
            return None

        latest = self.metrics[name][-1]
        return {
            "name": name,
            "value": latest.value,
            "timestamp": latest.timestamp.isoformat(),
            "tags": latest.tags,
        }

    def get_metric_history(self, name: str, hours: int = 1) -> List[Dict[str, Any]]:
        """Get metric history for the specified time period"""
        if name not in self.metrics:
            return []

        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        points = []

        for point in self.metrics[name]:
            if point.timestamp > cutoff_time:
                points.append(
                    {
                        "timestamp": point.timestamp.isoformat(),
                        "value": point.value,
                        "tags": point.tags,
                    }
                )

        return points

    def get_metric_stats(self, name: str, hours: int = 1) -> Dict[str, Any]:
        """Get statistical analysis for a metric"""
        history = self.get_metric_history(name, hours)

        if not history:
            return {"name": name, "count": 0}

        values = [point["value"] for point in history]

        return {
            "name": name,
            "count": len(values),
            "min": min(values),
            "max": max(values),
            "avg": sum(values) / len(values),
            "latest": values[-1],
            "first": values[0],
            "change": values[-1] - values[0] if len(values) > 1 else 0,
            "time_range_hours": hours,
            "data_points": len(values),
        }

    async def _collect_system_metrics(self):
        """Collect system performance metrics"""
        while self.running:
            try:
                # CPU metrics
                cpu_percent = self.process.cpu_percent()
                self.record_gauge("system_cpu_percent", cpu_percent)

                # Memory metrics
                memory_info = self.process.memory_info()
                self.record_gauge("system_memory_rss_mb", memory_info.rss / 1024 / 1024)
                self.record_gauge("system_memory_vms_mb", memory_info.vms / 1024 / 1024)

                # System memory
                system_memory = psutil.virtual_memory()
                self.record_gauge("system_memory_percent", system_memory.percent)
                self.record_gauge(
                    "system_memory_available_mb", system_memory.available / 1024 / 1024
                )

                # Disk I/O
                io_counters = self.process.io_counters()
                self.record_gauge(
                    "system_disk_read_mb", io_counters.read_bytes / 1024 / 1024
                )
                self.record_gauge(
                    "system_disk_write_mb", io_counters.write_bytes / 1024 / 1024
                )

                # Network connections
                connections = len(self.process.connections())
                self.record_gauge("system_connections", connections)

                # Thread count
                thread_count = self.process.num_threads()
                self.record_gauge("system_threads", thread_count)

                # File descriptors (Unix only)
                try:
                    fd_count = self.process.num_fds()
                    self.record_gauge("system_file_descriptors", fd_count)
                except AttributeError:
                    pass  # Windows doesn't have this

                # Uptime
                uptime_seconds = (datetime.utcnow() - self.start_time).total_seconds()
                self.record_gauge("system_uptime_seconds", uptime_seconds)

                logger.debug(
                    "System metrics collected",
                    cpu_percent=cpu_percent,
                    memory_mb=memory_info.rss / 1024 / 1024,
                    connections=connections,
                )

                await asyncio.sleep(self.collection_interval)

            except Exception as e:
                logger.error("System metrics collection error", error=str(e))
                await asyncio.sleep(self.collection_interval)

    async def _cleanup_old_metrics(self):
        """Clean up old metric data points"""
        while self.running:
            try:
                await asyncio.sleep(300)  # Clean up every 5 minutes

                cutoff_time = datetime.utcnow() - timedelta(hours=self.retention_hours)
                cleaned_count = 0

                for metric_name in list(self.metrics.keys()):
                    initial_count = len(self.metrics[metric_name])
                    self._cleanup_metric(metric_name, cutoff_time)
                    cleaned_count += initial_count - len(self.metrics[metric_name])

                if cleaned_count > 0:
                    logger.debug("Old metrics cleaned up", count=cleaned_count)

            except Exception as e:
                logger.error("Metrics cleanup error", error=str(e))

    def _cleanup_metric(self, name: str, cutoff_time: datetime = None):
        """Clean up old data points for a specific metric"""
        if cutoff_time is None:
            cutoff_time = datetime.utcnow() - timedelta(hours=self.retention_hours)

        if name in self.metrics:
            while self.metrics[name] and self.metrics[name][0].timestamp < cutoff_time:
                self.metrics[name].popleft()

    def get_all_metrics_summary(self) -> Dict[str, Any]:
        """Get summary of all collected metrics"""
        summary = {
            "total_metrics": len(self.metrics),
            "collection_running": self.running,
            "uptime_seconds": (datetime.utcnow() - self.start_time).total_seconds(),
            "retention_hours": self.retention_hours,
            "collection_interval_seconds": self.collection_interval,
            "metrics": {},
        }

        # Get latest values for all metrics
        for name in self.metrics.keys():
            latest = self.get_latest_metric(name)
            if latest:
                summary["metrics"][name] = {
                    "latest_value": latest["value"],
                    "latest_timestamp": latest["timestamp"],
                    "data_points": len(self.metrics[name]),
                }

        return summary

    def get_performance_report(self) -> Dict[str, Any]:
        """Generate comprehensive performance report"""
        report = {
            "timestamp": datetime.utcnow().isoformat(),
            "uptime_seconds": (datetime.utcnow() - self.start_time).total_seconds(),
            "system_performance": {},
            "application_metrics": {},
        }

        # System performance analysis
        system_metrics = [
            "system_cpu_percent",
            "system_memory_percent",
            "system_memory_rss_mb",
            "system_connections",
            "system_threads",
        ]

        for metric in system_metrics:
            stats = self.get_metric_stats(metric, hours=1)
            if stats["count"] > 0:
                report["system_performance"][metric] = stats

        # Application metrics analysis
        app_metrics = [
            name for name in self.metrics.keys() if not name.startswith("system_")
        ]

        for metric in app_metrics:
            stats = self.get_metric_stats(metric, hours=1)
            if stats["count"] > 0:
                report["application_metrics"][metric] = stats

        # Performance warnings
        warnings = []

        # Check high CPU usage
        if "system_cpu_percent" in report["system_performance"]:
            cpu_avg = report["system_performance"]["system_cpu_percent"]["avg"]
            if cpu_avg > 80:
                warnings.append(f"High CPU usage: {cpu_avg:.1f}%")

        # Check high memory usage
        if "system_memory_percent" in report["system_performance"]:
            mem_avg = report["system_performance"]["system_memory_percent"]["avg"]
            if mem_avg > 85:
                warnings.append(f"High memory usage: {mem_avg:.1f}%")

        # Check connection count
        if "system_connections" in report["system_performance"]:
            conn_max = report["system_performance"]["system_connections"]["max"]
            if conn_max > 100:
                warnings.append(f"High connection count: {conn_max}")

        report["warnings"] = warnings
        report["health_score"] = self._calculate_health_score(report)

        return report

    def _calculate_health_score(self, report: Dict[str, Any]) -> float:
        """Calculate overall system health score (0-100)"""
        score = 100.0

        # Penalize high resource usage
        if "system_cpu_percent" in report["system_performance"]:
            cpu_avg = report["system_performance"]["system_cpu_percent"]["avg"]
            if cpu_avg > 50:
                score -= (cpu_avg - 50) * 0.5

        if "system_memory_percent" in report["system_performance"]:
            mem_avg = report["system_performance"]["system_memory_percent"]["avg"]
            if mem_avg > 70:
                score -= (mem_avg - 70) * 0.7

        # Penalize warnings
        score -= len(report["warnings"]) * 10

        return max(0.0, min(100.0, score))

    def export_metrics(self, format: str = "json") -> str:
        """Export metrics in various formats"""
        if format == "json":
            import json

            data = {}
            for name, points in self.metrics.items():
                data[name] = [
                    {
                        "timestamp": point.timestamp.isoformat(),
                        "value": point.value,
                        "tags": point.tags,
                    }
                    for point in points
                ]
            return json.dumps(data, indent=2)

        elif format == "csv":
            import csv
            import io

            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(["metric_name", "timestamp", "value", "tags"])

            for name, points in self.metrics.items():
                for point in points:
                    tags_str = ",".join(
                        f"{k}={v}" for k, v in (point.tags or {}).items()
                    )
                    writer.writerow(
                        [name, point.timestamp.isoformat(), point.value, tags_str]
                    )

            return output.getvalue()

        else:
            raise ValueError(f"Unsupported export format: {format}")


# Context manager for timing operations
class MetricsTimer:
    """Context manager for timing operations"""

    def __init__(
        self, collector: MetricsCollector, metric_name: str, tags: Dict[str, str] = None
    ):
        self.collector = collector
        self.metric_name = metric_name
        self.tags = tags or {}
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time:
            duration_ms = (time.time() - self.start_time) * 1000
            self.collector.record_timer(self.metric_name, duration_ms, self.tags)

    async def __aenter__(self):
        self.start_time = time.time()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.start_time:
            duration_ms = (time.time() - self.start_time) * 1000
            self.collector.record_timer(self.metric_name, duration_ms, self.tags)
