"""
Alert handlers for different notification channels.
"""

import asyncio
import aiohttp
import smtplib
from typing import Dict, Any, Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import structlog

from .health_monitor import Alert, AlertSeverity

logger = structlog.get_logger()


class TelegramAlertHandler:
    """Send alerts via Telegram"""

    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"

    async def __call__(self, alert: Alert):
        """Send alert via Telegram"""
        try:
            # Format message
            severity_emoji = {
                AlertSeverity.INFO: "ℹ️",
                AlertSeverity.WARNING: "⚠️",
                AlertSeverity.ERROR: "❌",
                AlertSeverity.CRITICAL: "🚨",
            }

            emoji = severity_emoji.get(alert.severity, "📊")
            message = f"{emoji} **{alert.severity.value.upper()}**\n\n"
            message += f"**Component:** {alert.component}\n"
            message += f"**Message:** {alert.message}\n"
            message += (
                f"**Time:** {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
            )

            # Add details if present
            if alert.details:
                message += "\n**Details:**\n"
                for key, value in alert.details.items():
                    message += f"• {key}: {value}\n"

            # Send via Telegram API
            async with aiohttp.ClientSession() as session:
                url = f"{self.base_url}/sendMessage"
                payload = {
                    "chat_id": self.chat_id,
                    "text": message,
                    "parse_mode": "Markdown",
                }

                async with session.post(url, json=payload) as response:
                    if response.status == 200:
                        logger.info("Telegram alert sent", alert_id=alert.id)
                    else:
                        logger.error(
                            "Telegram alert failed",
                            status=response.status,
                            response=await response.text(),
                        )

        except Exception as e:
            logger.error(
                "Telegram alert handler error", error=str(e), alert_id=alert.id
            )


class EmailAlertHandler:
    """Send alerts via email"""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        username: str,
        password: str,
        from_email: str,
        to_emails: list,
    ):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_email = from_email
        self.to_emails = to_emails

    async def __call__(self, alert: Alert):
        """Send alert via email"""
        try:
            # Create email message
            msg = MIMEMultipart()
            msg["From"] = self.from_email
            msg["To"] = ", ".join(self.to_emails)
            msg["Subject"] = (
                f"[{alert.severity.value.upper()}] Copy Trading Bot Alert - {alert.component}"
            )

            # Create HTML body
            body = self._create_email_body(alert)
            msg.attach(MIMEText(body, "html"))

            # Send email
            await asyncio.get_event_loop().run_in_executor(None, self._send_email, msg)

            logger.info("Email alert sent", alert_id=alert.id, to=self.to_emails)

        except Exception as e:
            logger.error("Email alert handler error", error=str(e), alert_id=alert.id)

    def _send_email(self, msg: MIMEMultipart):
        """Send email (blocking operation)"""
        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)

    def _create_email_body(self, alert: Alert) -> str:
        """Create HTML email body"""
        severity_colors = {
            AlertSeverity.INFO: "#17a2b8",
            AlertSeverity.WARNING: "#ffc107",
            AlertSeverity.ERROR: "#dc3545",
            AlertSeverity.CRITICAL: "#6f42c1",
        }

        color = severity_colors.get(alert.severity, "#6c757d")

        html = f"""
        <html>
        <body>
            <div style="font-family: Arial, sans-serif; max-width: 600px;">
                <div style="background-color: {color}; color: white; padding: 20px; text-align: center;">
                    <h1>{alert.severity.value.upper()} ALERT</h1>
                </div>

                <div style="padding: 20px; background-color: #f8f9fa;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr>
                            <td style="padding: 8px; font-weight: bold; border-bottom: 1px solid #dee2e6;">Component:</td>
                            <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">{alert.component}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px; font-weight: bold; border-bottom: 1px solid #dee2e6;">Message:</td>
                            <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">{alert.message}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px; font-weight: bold; border-bottom: 1px solid #dee2e6;">Time:</td>
                            <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">{alert.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px; font-weight: bold; border-bottom: 1px solid #dee2e6;">Alert ID:</td>
                            <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">{alert.id}</td>
                        </tr>
                    </table>
        """

        # Add details if present
        if alert.details:
            html += """
                    <h3 style="margin-top: 20px;">Details:</h3>
                    <table style="width: 100%; border-collapse: collapse;">
            """
            for key, value in alert.details.items():
                html += f"""
                        <tr>
                            <td style="padding: 8px; font-weight: bold; border-bottom: 1px solid #dee2e6;">{key}:</td>
                            <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">{value}</td>
                        </tr>
                """
            html += "</table>"

        html += """
                </div>

                <div style="padding: 20px; text-align: center; color: #6c757d; font-size: 12px;">
                    <p>This alert was generated by the Hyperliquid Copy Trading Bot monitoring system.</p>
                    <p>Please do not reply to this email.</p>
                </div>
            </div>
        </body>
        </html>
        """

        return html


class SlackAlertHandler:
    """Send alerts via Slack webhook"""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    async def __call__(self, alert: Alert):
        """Send alert via Slack"""
        try:
            # Color coding for different severities
            severity_colors = {
                AlertSeverity.INFO: "#36a64f",
                AlertSeverity.WARNING: "#ff9500",
                AlertSeverity.ERROR: "#ff0000",
                AlertSeverity.CRITICAL: "#800080",
            }

            color = severity_colors.get(alert.severity, "#36a64f")

            # Create Slack payload
            payload = {
                "attachments": [
                    {
                        "color": color,
                        "title": f"{alert.severity.value.upper()} Alert",
                        "fields": [
                            {
                                "title": "Component",
                                "value": alert.component,
                                "short": True,
                            },
                            {
                                "title": "Time",
                                "value": alert.timestamp.strftime(
                                    "%Y-%m-%d %H:%M:%S UTC"
                                ),
                                "short": True,
                            },
                            {
                                "title": "Message",
                                "value": alert.message,
                                "short": False,
                            },
                        ],
                        "footer": "Copy Trading Bot",
                        "ts": int(alert.timestamp.timestamp()),
                    }
                ]
            }

            # Add details as fields
            if alert.details:
                for key, value in alert.details.items():
                    payload["attachments"][0]["fields"].append(
                        {
                            "title": key.replace("_", " ").title(),
                            "value": str(value),
                            "short": True,
                        }
                    )

            # Send to Slack
            async with aiohttp.ClientSession() as session:
                async with session.post(self.webhook_url, json=payload) as response:
                    if response.status == 200:
                        logger.info("Slack alert sent", alert_id=alert.id)
                    else:
                        logger.error(
                            "Slack alert failed",
                            status=response.status,
                            response=await response.text(),
                        )

        except Exception as e:
            logger.error("Slack alert handler error", error=str(e), alert_id=alert.id)


class WebhookAlertHandler:
    """Send alerts via generic webhook"""

    def __init__(self, webhook_url: str, headers: Optional[Dict[str, str]] = None):
        self.webhook_url = webhook_url
        self.headers = headers or {}

    async def __call__(self, alert: Alert):
        """Send alert via webhook"""
        try:
            # Create payload
            payload = {
                "alert_id": alert.id,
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

            # Send webhook
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url, json=payload, headers=self.headers
                ) as response:
                    if response.status < 300:
                        logger.info(
                            "Webhook alert sent",
                            alert_id=alert.id,
                            url=self.webhook_url,
                        )
                    else:
                        logger.error(
                            "Webhook alert failed",
                            status=response.status,
                            response=await response.text(),
                        )

        except Exception as e:
            logger.error("Webhook alert handler error", error=str(e), alert_id=alert.id)


class LogAlertHandler:
    """Log alerts to file"""

    def __init__(self, log_file: str = "alerts.log"):
        self.log_file = log_file

    async def __call__(self, alert: Alert):
        """Log alert to file"""
        try:
            log_entry = {
                "timestamp": alert.timestamp.isoformat(),
                "alert_id": alert.id,
                "severity": alert.severity.value,
                "component": alert.component,
                "message": alert.message,
                "details": alert.details,
            }

            # Write to file
            import json

            with open(self.log_file, "a") as f:
                f.write(json.dumps(log_entry) + "\n")

            logger.debug("Alert logged to file", alert_id=alert.id, file=self.log_file)

        except Exception as e:
            logger.error("Log alert handler error", error=str(e), alert_id=alert.id)


class ConsoleAlertHandler:
    """Print alerts to console"""

    async def __call__(self, alert: Alert):
        """Print alert to console"""
        try:
            severity_colors = {
                AlertSeverity.INFO: "\033[94m",  # Blue
                AlertSeverity.WARNING: "\033[93m",  # Yellow
                AlertSeverity.ERROR: "\033[91m",  # Red
                AlertSeverity.CRITICAL: "\033[95m",  # Magenta
            }

            reset_color = "\033[0m"
            color = severity_colors.get(alert.severity, "")

            print(f"\n{color}{'=' * 60}{reset_color}")
            print(f"{color}ALERT: {alert.severity.value.upper()}{reset_color}")
            print(f"{color}{'=' * 60}{reset_color}")
            print(f"Component: {alert.component}")
            print(f"Message: {alert.message}")
            print(f"Time: {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}")
            print(f"Alert ID: {alert.id}")

            if alert.details:
                print("\nDetails:")
                for key, value in alert.details.items():
                    print(f"  {key}: {value}")

            print(f"{color}{'=' * 60}{reset_color}\n")

            logger.info("Console alert displayed", alert_id=alert.id)

        except Exception as e:
            logger.error("Console alert handler error", error=str(e), alert_id=alert.id)


def create_alert_handlers(config: Dict[str, Any]) -> list:
    """Create alert handlers based on configuration"""
    handlers = []

    # Always add console handler for development
    handlers.append(ConsoleAlertHandler())

    # Add log file handler
    if config.get("log_alerts", True):
        log_file = config.get("alert_log_file", "alerts.log")
        handlers.append(LogAlertHandler(log_file))

    # Add Telegram handler
    if (
        config.get("telegram_alerts_enabled")
        and config.get("telegram_bot_token")
        and config.get("telegram_admin_chat_id")
    ):
        handlers.append(
            TelegramAlertHandler(
                config["telegram_bot_token"], config["telegram_admin_chat_id"]
            )
        )

    # Add email handler
    if config.get("email_alerts_enabled"):
        email_config = config.get("email_config", {})
        if all(
            key in email_config
            for key in [
                "smtp_host",
                "smtp_port",
                "username",
                "password",
                "from_email",
                "to_emails",
            ]
        ):
            handlers.append(EmailAlertHandler(**email_config))

    # Add Slack handler
    if config.get("slack_alerts_enabled") and config.get("slack_webhook_url"):
        handlers.append(SlackAlertHandler(config["slack_webhook_url"]))

    # Add generic webhook handler
    if config.get("webhook_alerts_enabled") and config.get("webhook_url"):
        headers = config.get("webhook_headers", {})
        handlers.append(WebhookAlertHandler(config["webhook_url"], headers))

    logger.info("Alert handlers created", count=len(handlers))
    return handlers
