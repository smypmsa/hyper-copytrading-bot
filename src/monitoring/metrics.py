"""
Comprehensive metrics collection and performance monitoring.
"""

import time
from typing import Dict, Any, List, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from collections import deque
import structlog
from decimal import Decimal

logger = structlog.get_logger()


@dataclass
class MetricPoint:
    """Single metric data point"""

    name: str
    value: Union[int, float, Decimal]
    timestamp: datetime
    tags: Dict[str, str] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CounterMetric:
    """Counter metric that only increases"""

    name: str
    value: int = 0
    tags: Dict[str, str] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def increment(self, amount: int = 1):
        """Increment counter value"""
        self.value += amount
        self.last_updated = datetime.utcnow()


@dataclass
class GaugeMetric:
    """Gauge metric that can go up or down"""

    name: str
    value: Union[int, float, Decimal] = 0
    tags: Dict[str, str] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def set(self, value: Union[int, float, Decimal]):
        """Set gauge value"""
        self.value = value
        self.last_updated = datetime.utcnow()

    def increment(self, amount: Union[int, float, Decimal] = 1):
        """Increment gauge value"""
        self.value += amount
        self.last_updated = datetime.utcnow()

    def decrement(self, amount: Union[int, float, Decimal] = 1):
        """Decrement gauge value"""
        self.value -= amount
        self.last_updated = datetime.utcnow()


@dataclass
class HistogramMetric:
    """Histogram metric for measuring distributions"""

    name: str
    values: deque = field(default_factory=lambda: deque(maxlen=1000))
    tags: Dict[str, str] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def observe(self, value: Union[int, float, Decimal]):
        """Add observation to histogram"""
        self.values.append(float(value))
        self.last_updated = datetime.utcnow()

    def get_percentiles(self, percentiles: List[float] = None) -> Dict[str, float]:
        """Calculate percentiles"""
        if not self.values:
            return {}

        if percentiles is None:
            percentiles = [50, 95, 99]

        sorted_values = sorted(self.values)
        result = {}

        for p in percentiles:
            if p < 0 or p > 100:
                continue
            index = int((p / 100) * (len(sorted_values) - 1))
            result[f"p{p}"] = sorted_values[index]

        return result

    def get_stats(self) -> Dict[str, float]:
        """Get basic statistics"""
        if not self.values:
            return {"count": 0, "sum": 0, "min": 0, "max": 0, "avg": 0}

        values_list = list(self.values)
        return {
            "count": len(values_list),
            "sum": sum(values_list),
            "min": min(values_list),
            "max": max(values_list),
            "avg": sum(values_list) / len(values_list),
        }


class MetricsCollector:
    """Comprehensive metrics collection system"""

    def __init__(self):
        self.counters: Dict[str, CounterMetric] = {}
        self.gauges: Dict[str, GaugeMetric] = {}
        self.histograms: Dict[str, HistogramMetric] = {}
        self.metric_history: List[MetricPoint] = []
        self.collection_enabled = True

        # Initialize trading-specific metrics
        self._initialize_trading_metrics()

    def _initialize_trading_metrics(self):
        """Initialize trading-specific metrics"""
        # Order execution metrics
        self.counters["orders_total"] = CounterMetric("orders_total")
        self.counters["orders_successful"] = CounterMetric("orders_successful")
        self.counters["orders_failed"] = CounterMetric("orders_failed")
        self.counters["orders_cancelled"] = CounterMetric("orders_cancelled")

        # API metrics
        self.counters["api_requests_total"] = CounterMetric("api_requests_total")
        self.counters["api_errors_total"] = CounterMetric("api_errors_total")
        self.counters["websocket_reconnections"] = CounterMetric(
            "websocket_reconnections"
        )

        # Trading volume and performance
        self.gauges["active_positions"] = GaugeMetric("active_positions")
        self.gauges["account_balance"] = GaugeMetric("account_balance")
        self.gauges["unrealized_pnl"] = GaugeMetric("unrealized_pnl")
        self.gauges["daily_volume"] = GaugeMetric("daily_volume")

        # Performance histograms
        self.histograms["order_execution_time_ms"] = HistogramMetric(
            "order_execution_time_ms"
        )
        self.histograms["api_response_time_ms"] = HistogramMetric(
            "api_response_time_ms"
        )
        self.histograms["websocket_message_processing_ms"] = HistogramMetric(
            "websocket_message_processing_ms"
        )
        self.histograms["trade_size_usd"] = HistogramMetric("trade_size_usd")

    def increment_counter(
        self, name: str, amount: int = 1, tags: Dict[str, str] = None
    ):
        """Increment a counter metric"""
        if not self.collection_enabled:
            return

        key = self._get_metric_key(name, tags)
        if key not in self.counters:
            self.counters[key] = CounterMetric(name, tags=tags or {})

        self.counters[key].increment(amount)
        self._record_metric_point(name, self.counters[key].value, tags)

    def set_gauge(
        self, name: str, value: Union[int, float, Decimal], tags: Dict[str, str] = None
    ):
        """Set a gauge metric value"""
        if not self.collection_enabled:
            return

        key = self._get_metric_key(name, tags)
        if key not in self.gauges:
            self.gauges[key] = GaugeMetric(name, tags=tags or {})

        self.gauges[key].set(value)
        self._record_metric_point(name, self.gauges[key].value, tags)

    def increment_gauge(
        self,
        name: str,
        amount: Union[int, float, Decimal] = 1,
        tags: Dict[str, str] = None,
    ):
        """Increment a gauge metric"""
        if not self.collection_enabled:
            return

        key = self._get_metric_key(name, tags)
        if key not in self.gauges:
            self.gauges[key] = GaugeMetric(name, tags=tags or {})

        self.gauges[key].increment(amount)
        self._record_metric_point(name, self.gauges[key].value, tags)

    def observe_histogram(
        self, name: str, value: Union[int, float, Decimal], tags: Dict[str, str] = None
    ):
        """Add observation to histogram metric"""
        if not self.collection_enabled:
            return

        key = self._get_metric_key(name, tags)
        if key not in self.histograms:
            self.histograms[key] = HistogramMetric(name, tags=tags or {})

        self.histograms[key].observe(value)
        self._record_metric_point(name, value, tags)

    def time_operation(self, name: str, tags: Dict[str, str] = None):
        """Context manager to time operations"""
        return OperationTimer(self, name, tags)

    def get_metric_summary(self) -> Dict[str, Any]:
        """Get summary of all current metrics"""
        summary = {
            "timestamp": datetime.utcnow().isoformat(),
            "counters": {},
            "gauges": {},
            "histograms": {},
        }

        # Counters
        for key, counter in self.counters.items():
            summary["counters"][key] = {
                "value": counter.value,
                "tags": counter.tags,
                "last_updated": counter.last_updated.isoformat(),
            }

        # Gauges
        for key, gauge in self.gauges.items():
            summary["gauges"][key] = {
                "value": float(gauge.value),
                "tags": gauge.tags,
                "last_updated": gauge.last_updated.isoformat(),
            }

        # Histograms
        for key, histogram in self.histograms.items():
            stats = histogram.get_stats()
            percentiles = histogram.get_percentiles()
            summary["histograms"][key] = {
                "stats": stats,
                "percentiles": percentiles,
                "tags": histogram.tags,
                "last_updated": histogram.last_updated.isoformat(),
            }

        return summary

    def get_trading_metrics(self) -> Dict[str, Any]:
        """Get trading-specific metrics summary"""
        trading_metrics = {}

        # Order execution metrics
        total_orders = self.counters.get(
            "orders_total", CounterMetric("orders_total")
        ).value
        successful_orders = self.counters.get(
            "orders_successful", CounterMetric("orders_successful")
        ).value
        failed_orders = self.counters.get(
            "orders_failed", CounterMetric("orders_failed")
        ).value

        success_rate = (
            (successful_orders / total_orders * 100) if total_orders > 0 else 0
        )

        trading_metrics["order_execution"] = {
            "total_orders": total_orders,
            "successful_orders": successful_orders,
            "failed_orders": failed_orders,
            "success_rate_percentage": success_rate,
        }

        # Performance metrics
        exec_time_hist = self.histograms.get("order_execution_time_ms")
        if exec_time_hist:
            exec_stats = exec_time_hist.get_stats()
            exec_percentiles = exec_time_hist.get_percentiles()
            trading_metrics["performance"] = {
                "average_execution_time_ms": exec_stats.get("avg", 0),
                "p95_execution_time_ms": exec_percentiles.get("p95", 0),
                "fastest_execution_ms": exec_stats.get("min", 0),
                "slowest_execution_ms": exec_stats.get("max", 0),
            }

        # Portfolio metrics
        trading_metrics["portfolio"] = {
            "active_positions": float(
                self.gauges.get(
                    "active_positions", GaugeMetric("active_positions")
                ).value
            ),
            "account_balance": float(
                self.gauges.get("account_balance", GaugeMetric("account_balance")).value
            ),
            "unrealized_pnl": float(
                self.gauges.get("unrealized_pnl", GaugeMetric("unrealized_pnl")).value
            ),
            "daily_volume": float(
                self.gauges.get("daily_volume", GaugeMetric("daily_volume")).value
            ),
        }

        # API health metrics
        total_api_requests = self.counters.get(
            "api_requests_total", CounterMetric("api_requests_total")
        ).value
        api_errors = self.counters.get(
            "api_errors_total", CounterMetric("api_errors_total")
        ).value
        api_error_rate = (
            (api_errors / total_api_requests * 100) if total_api_requests > 0 else 0
        )

        trading_metrics["api_health"] = {
            "total_requests": total_api_requests,
            "error_count": api_errors,
            "error_rate_percentage": api_error_rate,
            "websocket_reconnections": self.counters.get(
                "websocket_reconnections", CounterMetric("websocket_reconnections")
            ).value,
        }

        return trading_metrics

    def get_metric_history(self, name: str, hours: int = 24) -> List[Dict[str, Any]]:
        """Get historical data for a specific metric"""
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)

        history = [
            {
                "name": point.name,
                "value": float(point.value),
                "timestamp": point.timestamp.isoformat(),
                "tags": point.tags,
            }
            for point in self.metric_history
            if point.name == name and point.timestamp >= cutoff_time
        ]

        return sorted(history, key=lambda x: x["timestamp"])

    def reset_metrics(self):
        """Reset all metrics"""
        self.counters.clear()
        self.gauges.clear()
        self.histograms.clear()
        self.metric_history.clear()
        self._initialize_trading_metrics()
        logger.info("All metrics reset")

    def export_prometheus_format(self) -> str:
        """Export metrics in Prometheus format"""
        lines = []

        # Export counters
        for key, counter in self.counters.items():
            tags_str = ",".join([f'{k}="{v}"' for k, v in counter.tags.items()])
            tags_part = f"{{{tags_str}}}" if tags_str else ""
            lines.append(f"# TYPE {counter.name} counter")
            lines.append(f"{counter.name}{tags_part} {counter.value}")

        # Export gauges
        for key, gauge in self.gauges.items():
            tags_str = ",".join([f'{k}="{v}"' for k, v in gauge.tags.items()])
            tags_part = f"{{{tags_str}}}" if tags_str else ""
            lines.append(f"# TYPE {gauge.name} gauge")
            lines.append(f"{gauge.name}{tags_part} {gauge.value}")

        # Export histograms
        for key, histogram in self.histograms.items():
            tags_str = ",".join([f'{k}="{v}"' for k, v in histogram.tags.items()])
            tags_part = f"{{{tags_str}}}" if tags_str else ""
            stats = histogram.get_stats()
            percentiles = histogram.get_percentiles()

            lines.append(f"# TYPE {histogram.name} histogram")
            lines.append(f"{histogram.name}_count{tags_part} {stats['count']}")
            lines.append(f"{histogram.name}_sum{tags_part} {stats['sum']}")

            for percentile, value in percentiles.items():
                quantile = (
                    float(percentile[1:]) / 100
                )  # Remove 'p' and convert to decimal
                quantile_tags = f'quantile="{quantile}"'
                if tags_str:
                    quantile_tags = f"{tags_str},{quantile_tags}"
                lines.append(f"{histogram.name}{{{quantile_tags}}} {value}")

        return "\n".join(lines)

    def _get_metric_key(self, name: str, tags: Dict[str, str] = None) -> str:
        """Generate unique key for metric with tags"""
        if not tags:
            return name

        sorted_tags = sorted(tags.items())
        tags_str = ",".join([f"{k}={v}" for k, v in sorted_tags])
        return f"{name}[{tags_str}]"

    def _record_metric_point(
        self, name: str, value: Union[int, float, Decimal], tags: Dict[str, str] = None
    ):
        """Record metric point in history"""
        point = MetricPoint(
            name=name, value=value, timestamp=datetime.utcnow(), tags=tags or {}
        )

        self.metric_history.append(point)

        # Keep only last 10000 points to prevent memory issues
        if len(self.metric_history) > 10000:
            self.metric_history = self.metric_history[-10000:]


class OperationTimer:
    """Context manager for timing operations"""

    def __init__(
        self, collector: MetricsCollector, name: str, tags: Dict[str, str] = None
    ):
        self.collector = collector
        self.name = name
        self.tags = tags or {}
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time:
            duration_ms = (time.time() - self.start_time) * 1000
            self.collector.observe_histogram(self.name, duration_ms, self.tags)


# Global metrics collector instance
metrics_collector = MetricsCollector()
