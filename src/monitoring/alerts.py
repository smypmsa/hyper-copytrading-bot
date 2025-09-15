"""
Comprehensive alerting system for copy trading bot.
"""

from typing import Dict, Any, List
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import structlog

logger = structlog.get_logger()


class AlertSeverity(Enum):
    """Alert severity levels"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(Enum):
    """Alert status"""

    ACTIVE = "active"
    RESOLVED = "resolved"
    ACKNOWLEDGED = "acknowledged"


@dataclass
class Alert:
    """Alert data structure"""

    id: str
    title: str
    description: str
    severity: AlertSeverity
    status: AlertStatus = AlertStatus.ACTIVE
    created_at: datetime = field(default_factory=datetime.utcnow)
    source: str = "system"
    metadata: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert alert to dictionary"""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "severity": self.severity.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "source": self.source,
            "metadata": self.metadata,
            "tags": self.tags,
        }


class AlertManager:
    """Comprehensive alert management system"""

    def __init__(self):
        self.active_alerts: Dict[str, Alert] = {}
        self.alert_history: List[Alert] = []
        self.alert_counter = 0

    async def create_alert(
        self,
        title: str,
        description: str,
        severity: AlertSeverity,
        source: str = "system",
        metadata: Dict[str, Any] = None,
        tags: List[str] = None,
    ) -> Alert:
        """Create new alert"""
        self.alert_counter += 1
        alert_id = f"alert_{self.alert_counter}_{int(datetime.utcnow().timestamp())}"

        alert = Alert(
            id=alert_id,
            title=title,
            description=description,
            severity=severity,
            source=source,
            metadata=metadata or {},
            tags=tags or [],
        )

        self.active_alerts[alert_id] = alert
        self.alert_history.append(alert)

        # Log alert
        if severity == AlertSeverity.CRITICAL:
            logger.critical("CRITICAL ALERT", alert=alert.to_dict())
        elif severity == AlertSeverity.HIGH:
            logger.error("HIGH SEVERITY ALERT", alert=alert.to_dict())
        elif severity == AlertSeverity.MEDIUM:
            logger.warning("MEDIUM SEVERITY ALERT", alert=alert.to_dict())
        else:
            logger.info("LOW SEVERITY ALERT", alert=alert.to_dict())

        return alert

    async def resolve_alert(self, alert_id: str) -> bool:
        """Resolve an active alert"""
        if alert_id not in self.active_alerts:
            return False

        alert = self.active_alerts[alert_id]
        alert.status = AlertStatus.RESOLVED
        del self.active_alerts[alert_id]

        logger.info("Alert resolved", alert_id=alert_id)
        return True

    def get_active_alerts(self) -> List[Dict[str, Any]]:
        """Get all active alerts"""
        alerts = list(self.active_alerts.values())
        return [
            alert.to_dict()
            for alert in sorted(alerts, key=lambda x: x.created_at, reverse=True)
        ]


# Global alert manager instance
alert_manager = AlertManager()
