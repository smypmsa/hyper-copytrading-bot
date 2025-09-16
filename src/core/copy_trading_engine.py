"""
Main copy trading engine that orchestrates all components.
"""

import asyncio
from typing import Dict, List, Any, Set
from datetime import datetime, timedelta
import structlog

from ..database.manager import DatabaseManager
from ..api.hyperliquid_client import HyperliquidClient
from ..trading.order_executor import OrderExecutor
from ..trading.websocket_manager import WebSocketManager
from ..telegram.bot import TelegramBot
from ..monitoring.health_monitor import HealthMonitor, HealthCheck
from ..monitoring.alert_handlers import create_alert_handlers
from ..monitoring.metrics_collector import MetricsCollector, MetricsTimer
from ..monitoring.health_monitor import (
    check_database_connection,
    check_hyperliquid_api,
    check_websocket_connection,
    check_order_executor_health,
)
from .optimized_clients import create_optimized_clients
from .performance_optimizer import PerformanceTracker, BatchProcessor

logger = structlog.get_logger()


class CopyTradingEngine:
    """
    Main engine that coordinates copy trading operations across all components.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.running = False

        # Initialize base components
        base_db_manager = DatabaseManager(config.get("database_path", "copytrading.db"))
        base_hyperliquid_client = HyperliquidClient(
            api_key=config.get("hyperliquid_api_key"),
            private_key=config.get(
                "hyperliquid_private_key", config.get("hyperliquid_secret_key")
            ),
            testnet=config.get("testnet", True),
        )
        base_order_executor = OrderExecutor(base_hyperliquid_client)

        # Create optimized clients with shared caching
        self._optimization_task = None
        self._base_components = (
            base_db_manager,
            base_hyperliquid_client,
            base_order_executor,
        )
        self.ws_manager = WebSocketManager(
            config.get("websocket_url", "wss://api.hyperliquid-testnet.xyz/ws")
        )

        # Telegram bot (will be initialized later)
        self.telegram_token = config.get("telegram_bot_token")
        self.telegram_bot = None

        # Active leaders being monitored
        self.active_leaders: Set[str] = set()

        # Performance tracking
        self.stats = {
            "trades_processed": 0,
            "trades_executed": 0,
            "trades_failed": 0,
            "last_trade_time": None,
            "uptime_start": datetime.utcnow(),
        }

        # Initialize performance optimization components
        self.performance_tracker = PerformanceTracker(window_size=1000)
        self.batch_processor = BatchProcessor(batch_size=10, flush_interval=1.0)

        # Initialize monitoring components
        self.metrics_collector = MetricsCollector(retention_hours=24)

        # Create alert handlers based on configuration
        alert_handlers = create_alert_handlers(config)
        self.health_monitor = HealthMonitor(alert_handlers)

        # These will be set after optimization initialization
        self.db_manager = None
        self.hyperliquid_client = None
        self.order_executor = None
        self.cache_manager = None

        # Register WebSocket event handlers
        self._setup_event_handlers()

    async def initialize(self):
        """Initialize all components"""
        logger.info("Initializing copy trading engine")

        # Initialize optimized clients
        await self._initialize_optimized_clients()

        # Initialize database
        await self.db_manager.initialize()
        logger.info("Database initialized")

        # Test Hyperliquid connection
        if await self.hyperliquid_client.test_connection():
            logger.info("Hyperliquid connection verified")
        else:
            raise RuntimeError("Failed to connect to Hyperliquid API")

        # Initialize Telegram bot if configured
        if self.telegram_token:
            self.telegram_bot = TelegramBot(self.telegram_token, self.db_manager)
            logger.info("Telegram bot created")

        # Setup health checks after clients are initialized
        self._setup_health_checks()

        # Start monitoring components
        await self._start_monitoring()

        logger.info("Copy trading engine initialization complete")

    async def _initialize_optimized_clients(self):
        """Initialize optimized clients with caching and performance tracking"""
        logger.info("Initializing performance-optimized clients")

        base_db, base_client, base_executor = self._base_components

        # Create optimized clients with shared cache
        (
            self.db_manager,
            self.hyperliquid_client,
            self.order_executor,
            self.cache_manager,
        ) = await create_optimized_clients(base_db, base_client, base_executor)

        logger.info("Optimized clients initialized with caching enabled")

    async def start(self):
        """Start the copy trading engine"""
        if self.running:
            logger.warning("Engine already running")
            return

        logger.info("Starting copy trading engine")
        self.running = True
        self.stats["uptime_start"] = datetime.utcnow()

        try:
            # Start WebSocket connection
            await self.ws_manager.connect()
            await self.ws_manager.start_monitoring()

            # Load and monitor active leaders
            await self._load_active_leaders()

            # Start background tasks
            tasks = [
                asyncio.create_task(self._monitoring_loop()),
                asyncio.create_task(self._cleanup_loop()),
                asyncio.create_task(self._stats_update_loop()),
                asyncio.create_task(self.health_monitor.start()),
                asyncio.create_task(self.metrics_collector.start()),
            ]

            # Start Telegram bot if configured
            if self.telegram_bot:
                tasks.append(asyncio.create_task(self.telegram_bot.start()))

            logger.info("Copy trading engine started successfully")

            # Wait for tasks
            await asyncio.gather(*tasks, return_exceptions=True)

        except ConnectionError as e:
            logger.error("Network connection failed during startup", error=str(e))
            raise
        except PermissionError as e:
            logger.error("Permission denied during startup", error=str(e))
            raise
        except RuntimeError as e:
            logger.error("Runtime error during startup", error=str(e))
            raise
        except Exception as e:
            logger.critical(
                "Unexpected error during engine startup",
                error=str(e),
                error_type=type(e).__name__
            )
            raise
        finally:
            await self.stop()

    async def stop(self):
        """Stop the copy trading engine"""
        if not self.running:
            return

        logger.info("Stopping copy trading engine")
        self.running = False

        # Disconnect WebSocket
        await self.ws_manager.disconnect()

        # Stop monitoring components
        await self.health_monitor.stop()
        await self.metrics_collector.stop()

        # Stop Telegram bot
        if self.telegram_bot:
            await self.telegram_bot.stop()

        # Close database connections
        await self.db_manager.close()

        logger.info("Copy trading engine stopped")

    async def add_leader(
        self, leader_address: str, user_id: int, copy_ratio: float = 0.1
    ) -> bool:
        """Add a leader to monitor for a specific user"""
        try:
            # Add to database
            success = await self.db_manager.add_leader_subscription(
                user_id, leader_address, copy_ratio
            )

            if success:
                # Subscribe to WebSocket events for this leader
                await self.ws_manager.subscribe_to_leader(leader_address)
                self.active_leaders.add(leader_address)

                logger.info(
                    "Leader added", leader=leader_address[:8] + "...", user_id=user_id
                )

                # Notify via Telegram if available
                if self.telegram_bot:
                    await self.telegram_bot.send_message(
                        user_id,
                        f"✅ Now monitoring leader: {leader_address[:8]}...\n"
                        f"You'll receive copy trades based on your settings.",
                    )

                return True

        except Exception as e:
            logger.error("Failed to add leader", error=str(e), leader=leader_address)

            if self.telegram_bot:
                await self.telegram_bot.send_message(
                    user_id, f"❌ Failed to add leader: {str(e)}"
                )

        return False

    async def remove_leader(self, leader_address: str, user_id: int) -> bool:
        """Remove a leader subscription for a specific user"""
        try:
            # Remove from database
            success = await self.db_manager.remove_leader_subscription(
                user_id, leader_address
            )

            if success:
                # Check if any other users are still following this leader
                remaining_followers = await self.db_manager.get_leader_followers(
                    leader_address
                )

                if not remaining_followers:
                    # No one else following, unsubscribe from WebSocket
                    await self.ws_manager.unsubscribe_from_leader(leader_address)
                    self.active_leaders.discard(leader_address)

                logger.info(
                    "Leader removed", leader=leader_address[:8] + "...", user_id=user_id
                )

                if self.telegram_bot:
                    await self.telegram_bot.send_message(
                        user_id,
                        f"✅ Stopped monitoring leader: {leader_address[:8]}...",
                    )

                return True

        except Exception as e:
            logger.error("Failed to remove leader", error=str(e), leader=leader_address)

            if self.telegram_bot:
                await self.telegram_bot.send_message(
                    user_id, f"❌ Failed to remove leader: {str(e)}"
                )

        return False

    async def process_leader_trade(self, trade_event: Dict[str, Any]):
        """Process a trade event from a monitored leader"""
        async with MetricsTimer(self.metrics_collector, "trade_processing"):
            try:
                self.stats["trades_processed"] += 1
                self.stats["last_trade_time"] = datetime.utcnow()

                # Record metrics
                self.metrics_collector.record_counter("trades_processed_total")
                self.metrics_collector.record_gauge(
                    "last_trade_timestamp", datetime.utcnow().timestamp()
                )

                # Extract trade information
                leader_address = trade_event.get(
                    "user", trade_event.get("data", {}).get("user")
                )
                if not leader_address or leader_address not in self.active_leaders:
                    return

                # Get trade details
                trade_data = trade_event.get("data", {})
                if not trade_data:
                    logger.warning("No trade data in event", event=trade_event)
                    return

                # Extract fills (actual trades)
                fills = trade_data.get("fills", [])
                if not fills:
                    return

                logger.info(
                    "Processing leader trade",
                    leader=leader_address[:8] + "...",
                    fills_count=len(fills),
                )

                # Process each fill
                for fill in fills:
                    await self._process_single_fill(leader_address, fill)

            except (ValueError, KeyError) as e:
                logger.error(
                    "Invalid trade event data", error=str(e), event=trade_event
                )
                self.stats["trades_failed"] += 1
                self.metrics_collector.record_counter("trades_failed_total")
            except ConnectionError as e:
                logger.error(
                    "Database connection error during trade processing", error=str(e)
                )
                self.stats["trades_failed"] += 1
                self.metrics_collector.record_counter("database_connection_errors")
            except Exception as e:
                logger.critical(
                    "Unexpected error processing leader trade",
                    error=str(e),
                    event=trade_event,
                    error_type=type(e).__name__
                )
                self.stats["trades_failed"] += 1
                self.metrics_collector.record_counter("unexpected_errors")

    async def _process_single_fill(self, leader_address: str, fill: Dict[str, Any]):
        """Process a single fill from a leader"""
        try:
            # Get followers of this leader
            followers = await self.db_manager.get_leader_followers(leader_address)

            if not followers:
                return

            # Prepare original trade data
            original_trade = {
                "coin": fill.get("coin"),
                "side": fill.get("dir"),  # 'B' for buy, 'S' for sell
                "sz": fill.get("sz"),
                "px": fill.get("px"),
                "timestamp": fill.get("time", datetime.utcnow().isoformat()),
            }

            logger.info(
                "Executing copy trades",
                original_trade=original_trade,
                followers_count=len(followers),
            )

            # Prepare batch execution
            batch_trades = []

            for follower in followers:
                user_id = follower["user_id"]
                copy_ratio = follower.get("copy_ratio", 0.1)

                # Get user's risk settings
                risk_limits = await self._get_user_risk_limits(user_id)

                # Get user's wallet address
                user_data = await self.db_manager.get_user_by_telegram_id(user_id)
                if not user_data or not user_data.get("wallet_address"):
                    logger.warning("User missing wallet address", user_id=user_id)
                    continue

                batch_trades.append(
                    {
                        "original_trade": original_trade,
                        "copy_ratio": copy_ratio,
                        "follower_address": user_data["wallet_address"],
                        "risk_limits": risk_limits,
                        "user_id": user_id,
                    }
                )

            # Execute all copy trades in parallel
            if batch_trades:
                results = await self.order_executor.batch_execute_trades(
                    batch_trades,
                    max_concurrent=self.config.get("max_concurrent_trades", 5),
                )

                # Process results and send notifications
                await self._process_execution_results(results, batch_trades)

        except Exception as e:
            logger.error("Failed to process single fill", error=str(e), fill=fill)

    async def _process_execution_results(
        self, results: List[Dict[str, Any]], batch_trades: List[Dict[str, Any]]
    ):
        """Process execution results and send notifications"""
        successful_trades = 0

        for i, (result, trade_info) in enumerate(zip(results, batch_trades)):
            user_id = trade_info.get("user_id")

            if result.get("status") == "success":
                successful_trades += 1

                # Log successful trade
                await self.db_manager.log_copy_trade(
                    user_id=user_id,
                    leader_address=trade_info["original_trade"].get("user", ""),
                    original_trade=trade_info["original_trade"],
                    executed_trade=result,
                    status="filled",
                )

                # Send success notification
                if self.telegram_bot:
                    await self._send_success_notification(user_id, trade_info, result)

            else:
                # Log failed trade
                await self.db_manager.log_copy_trade(
                    user_id=user_id,
                    leader_address=trade_info["original_trade"].get("user", ""),
                    original_trade=trade_info["original_trade"],
                    executed_trade=result,
                    status="failed",
                )

                # Send failure notification if critical
                if (
                    result.get("status") in ["api_error", "system_error"]
                    and self.telegram_bot
                ):
                    await self._send_failure_notification(user_id, trade_info, result)

        # Update engine stats
        self.stats["trades_executed"] += successful_trades
        self.stats["trades_failed"] += len(results) - successful_trades

        logger.info(
            "Batch execution completed",
            successful=successful_trades,
            total=len(results),
        )

    async def _send_success_notification(
        self, user_id: int, trade_info: Dict, result: Dict
    ):
        """Send successful trade notification"""
        original = trade_info["original_trade"]

        message = (
            f"✅ Copy Trade Executed\n\n"
            f"Asset: {original['coin']}\n"
            f"Side: {'BUY' if original['side'] == 'B' else 'SELL'}\n"
            f"Size: {result['executed_size']}\n"
            f"Price: ${original['px']}\n"
            f"Copy Ratio: {trade_info['copy_ratio'] * 100:.1f}%\n"
            f"Execution Time: {result['execution_time_ms']:.0f}ms\n"
            f"Order ID: {result.get('order_id', 'N/A')}"
        )

        await self.telegram_bot.send_message(user_id, message)

    async def _send_failure_notification(
        self, user_id: int, trade_info: Dict, result: Dict
    ):
        """Send trade failure notification for critical errors"""
        original = trade_info["original_trade"]

        message = (
            f"⚠️ Copy Trade Failed\n\n"
            f"Asset: {original['coin']}\n"
            f"Side: {'BUY' if original['side'] == 'B' else 'SELL'}\n"
            f"Error: {result.get('error', result.get('error_msg', 'Trading system error'))}\n"
            f"Status: {result.get('status', 'unknown')}\n\n"
            f"Please check your settings and try again."
        )

        await self.telegram_bot.send_message(user_id, message)

    async def _get_user_risk_limits(self, user_id: int) -> Dict[str, Any]:
        """Get user-specific risk limits"""
        # This would typically come from user settings in the database
        # For now, return default risk limits
        return {
            "max_position_size": "10.0",
            "allowed_assets": ["BTC", "ETH", "SOL", "ARB", "DOGE"],
            "blacklisted_assets": [],
        }

    async def _load_active_leaders(self):
        """Load all leaders that have active followers"""
        try:
            leaders = await self.db_manager.get_all_active_leaders()

            for leader_address in leaders:
                await self.ws_manager.subscribe_to_leader(leader_address)
                self.active_leaders.add(leader_address)

            logger.info("Active leaders loaded", count=len(leaders))

        except ConnectionError as e:
            logger.error("Database connection error loading leaders", error=str(e))
            raise
        except TimeoutError as e:
            logger.warning("Timeout loading leaders, retrying later", error=str(e))
        except Exception as e:
            logger.critical(
                "Unexpected error loading active leaders",
                error=str(e),
                error_type=type(e).__name__
            )
            raise

    def _setup_event_handlers(self):
        """Setup WebSocket event handlers"""
        # Register handler for fill events (when leaders make trades)
        self.ws_manager.register_event_handler("fill", self.process_leader_trade)
        self.ws_manager.register_event_handler("userEvent", self.process_leader_trade)

        logger.info("WebSocket event handlers registered")

    async def _monitoring_loop(self):
        """Background monitoring loop"""
        while self.running:
            try:
                await asyncio.sleep(30)  # Check every 30 seconds

                # Check WebSocket connection health
                ws_status = self.ws_manager.get_subscription_status()
                if not ws_status["connected"] and ws_status["running"]:
                    logger.warning("WebSocket disconnected, attempting reconnect")

                # Check if we have any active subscriptions
                if len(self.active_leaders) == 0:
                    logger.debug("No active leaders being monitored")

            except Exception as e:
                logger.error("Error in monitoring loop", error=str(e))

    async def _cleanup_loop(self):
        """Background cleanup loop"""
        while self.running:
            try:
                await asyncio.sleep(3600)  # Run every hour

                # Clean up old trade logs (older than 30 days)
                cutoff_date = datetime.utcnow() - timedelta(days=30)
                await self.db_manager.cleanup_old_trades(cutoff_date)

            except Exception as e:
                logger.error("Error in cleanup loop", error=str(e))

    async def _stats_update_loop(self):
        """Background stats update loop"""
        while self.running:
            try:
                await asyncio.sleep(300)  # Update every 5 minutes

                # Log current stats
                uptime = datetime.utcnow() - self.stats["uptime_start"]

                logger.info(
                    "Engine stats",
                    trades_processed=self.stats["trades_processed"],
                    trades_executed=self.stats["trades_executed"],
                    trades_failed=self.stats["trades_failed"],
                    success_rate=self._calculate_success_rate(),
                    uptime_hours=uptime.total_seconds() / 3600,
                    active_leaders=len(self.active_leaders),
                )

            except Exception as e:
                logger.error("Error in stats update loop", error=str(e))

    def _calculate_success_rate(self) -> float:
        """Calculate current success rate"""
        total = self.stats["trades_executed"] + self.stats["trades_failed"]
        if total == 0:
            return 0.0
        return self.stats["trades_executed"] / total

    def get_engine_status(self) -> Dict[str, Any]:
        """Get current engine status"""
        uptime = datetime.utcnow() - self.stats["uptime_start"]

        return {
            "running": self.running,
            "uptime_seconds": uptime.total_seconds(),
            "active_leaders": len(self.active_leaders),
            "trades_processed": self.stats["trades_processed"],
            "trades_executed": self.stats["trades_executed"],
            "trades_failed": self.stats["trades_failed"],
            "success_rate": self._calculate_success_rate(),
            "last_trade_time": (
                self.stats["last_trade_time"].isoformat()
                if self.stats["last_trade_time"]
                else None
            ),
            "websocket_status": self.ws_manager.get_subscription_status(),
            "order_executor_stats": self.order_executor.get_execution_stats(),
            "health_monitor_status": self.health_monitor.get_health_status(),
            "metrics_summary": self.metrics_collector.get_all_metrics_summary(),
        }

    def _setup_health_checks(self):
        """Setup health monitoring checks"""
        # Database connectivity check
        db_check = HealthCheck(
            name="database_connection",
            check_function=lambda: check_database_connection(self.db_manager),
            interval_seconds=60,
            max_failures=3,
        )
        self.health_monitor.add_health_check(db_check)

        # Hyperliquid API check
        api_check = HealthCheck(
            name="hyperliquid_api",
            check_function=lambda: check_hyperliquid_api(self.hyperliquid_client),
            interval_seconds=120,
            max_failures=5,
        )
        self.health_monitor.add_health_check(api_check)

        # WebSocket connection check
        ws_check = HealthCheck(
            name="websocket_connection",
            check_function=lambda: check_websocket_connection(self.ws_manager),
            interval_seconds=90,
            max_failures=3,
        )
        self.health_monitor.add_health_check(ws_check)

        # Order executor health check
        executor_check = HealthCheck(
            name="order_executor",
            check_function=lambda: check_order_executor_health(self.order_executor),
            interval_seconds=300,
            max_failures=2,
        )
        self.health_monitor.add_health_check(executor_check)

        logger.info("Health checks configured", count=4)

    async def _start_monitoring(self):
        """Start monitoring components"""
        # Record initial metrics
        self.metrics_collector.record_gauge("engine_started", 1)
        self.metrics_collector.record_counter("engine_starts", 1)

        logger.info("Monitoring components started")
