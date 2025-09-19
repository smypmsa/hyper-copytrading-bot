"""
User feedback system for proper user feedback loops and operation confirmations.
"""

from typing import Optional, Dict, Any, List
from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from datetime import datetime
import asyncio
import structlog

logger = structlog.get_logger()


class FeedbackType:
    """Types of user feedback."""
    SUCCESS = "success"
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    PROGRESS = "progress"
    CONFIRMATION = "confirmation"


class FeedbackSystem:
    """
    Comprehensive user feedback system for operation confirmations,
    success/error messages, and progress indicators.
    """

    def __init__(self, db_manager, notification_manager):
        self.db = db_manager
        self.notification_manager = notification_manager
        self.pending_operations: Dict[str, Dict] = {}

    async def show_operation_confirmation(
        self,
        callback: types.CallbackQuery,
        operation: str,
        details: Dict[str, Any],
        confirmation_callback: str,
        cancel_callback: str = "main_menu"
    ) -> None:
        """
        Show confirmation dialog for user operations.

        Args:
            callback: Telegram callback query
            operation: Operation name
            details: Operation details to display
            confirmation_callback: Callback for confirmation
            cancel_callback: Callback for cancellation
        """
        try:
            operation_id = f"op_{int(datetime.utcnow().timestamp())}"
            self.pending_operations[operation_id] = {
                'operation': operation,
                'details': details,
                'user_id': callback.from_user.id,
                'timestamp': datetime.utcnow()
            }

            # Generate confirmation message based on operation type
            text, emoji = self._generate_confirmation_message(operation, details)

            keyboard = InlineKeyboardBuilder()
            keyboard.add(
                types.InlineKeyboardButton(
                    text="✅ Confirm",
                    callback_data=f"{confirmation_callback}_{operation_id}"
                )
            )
            keyboard.add(
                types.InlineKeyboardButton(
                    text="❌ Cancel",
                    callback_data=cancel_callback
                )
            )
            keyboard.adjust(2)

            await callback.message.edit_text(
                text=f"{emoji} <b>Confirm Operation</b>\n\n{text}",
                reply_markup=keyboard.as_markup(),
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Operation confirmation failed",
                        operation=operation,
                        user_id=callback.from_user.id,
                        error=str(e))
            await self.show_error_message(callback, "Failed to show confirmation dialog")

    async def show_progress_indicator(
        self,
        callback: types.CallbackQuery,
        operation: str,
        steps: List[str],
        current_step: int = 0
    ) -> None:
        """
        Show progress indicator for multi-step operations.

        Args:
            callback: Telegram callback query
            operation: Operation name
            steps: List of step descriptions
            current_step: Current step index (0-based)
        """
        try:
            total_steps = len(steps)
            progress_percentage = int((current_step / total_steps) * 100) if total_steps > 0 else 0

            # Create progress bar
            progress_bar = self._create_progress_bar(progress_percentage)

            text = f"⏳ <b>{operation}</b>\n\n"
            text += f"{progress_bar} {progress_percentage}%\n\n"

            # Show steps with status
            for i, step in enumerate(steps):
                if i < current_step:
                    status = "✅"
                elif i == current_step:
                    status = "⏳"
                else:
                    status = "⏸️"

                text += f"{status} {step}\n"

            if current_step < total_steps:
                text += f"\n🔄 <i>Processing step {current_step + 1}/{total_steps}...</i>"
            else:
                text += f"\n✅ <i>Operation completed successfully!</i>"

            keyboard = InlineKeyboardBuilder()
            if current_step >= total_steps:
                keyboard.add(
                    types.InlineKeyboardButton(
                        text="✅ Done",
                        callback_data="main_menu"
                    )
                )

            await callback.message.edit_text(
                text=text,
                reply_markup=keyboard.as_markup() if keyboard.as_markup().inline_keyboard else None,
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Progress indicator failed",
                        operation=operation,
                        user_id=callback.from_user.id,
                        error=str(e))

    async def show_success_message(
        self,
        callback: types.CallbackQuery,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        action_button: Optional[Dict[str, str]] = None,
        auto_dismiss: bool = True
    ) -> None:
        """
        Show success message to user.

        Args:
            callback: Telegram callback query
            message: Success message
            details: Additional details to display
            action_button: Optional action button {"text": "...", "callback": "..."}
            auto_dismiss: Whether to auto-dismiss after 3 seconds
        """
        try:
            text = f"✅ <b>Success</b>\n\n{message}"

            if details:
                text += "\n\n📋 <b>Details:</b>\n"
                for key, value in details.items():
                    formatted_key = key.replace('_', ' ').title()
                    text += f"• {formatted_key}: {value}\n"

            keyboard = InlineKeyboardBuilder()

            if action_button:
                keyboard.add(
                    types.InlineKeyboardButton(
                        text=action_button["text"],
                        callback_data=action_button["callback"]
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="🔙 Main Menu",
                    callback_data="main_menu"
                )
            )

            await callback.message.edit_text(
                text=text,
                reply_markup=keyboard.as_markup(),
                parse_mode="HTML"
            )

            # Auto-dismiss success message after 3 seconds
            if auto_dismiss:
                await asyncio.sleep(3)
                try:
                    # Check if message still exists and update to main menu
                    await callback.message.edit_text(
                        text="📱 <b>Main Menu</b>\n\nSelect an option:",
                        reply_markup=None,  # Would need main menu keyboard here
                        parse_mode="HTML"
                    )
                except Exception:
                    # Message might have been deleted or changed
                    pass

        except Exception as e:
            logger.error("Success message failed",
                        user_id=callback.from_user.id,
                        error=str(e))

    async def show_error_message(
        self,
        callback: types.CallbackQuery,
        message: str,
        error_code: Optional[str] = None,
        retry_callback: Optional[str] = None,
        details: Optional[str] = None
    ) -> None:
        """
        Show error message to user.

        Args:
            callback: Telegram callback query
            message: Error message
            error_code: Optional error code
            retry_callback: Optional retry button callback
            details: Additional error details
        """
        try:
            text = f"❌ <b>Error</b>\n\n{message}"

            if error_code:
                text += f"\n\n🔢 Error Code: <code>{error_code}</code>"

            if details:
                text += f"\n\n📝 Details: {details}"

            text += "\n\n💡 If this problem persists, please contact support."

            keyboard = InlineKeyboardBuilder()

            if retry_callback:
                keyboard.add(
                    types.InlineKeyboardButton(
                        text="🔄 Retry",
                        callback_data=retry_callback
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="🏠 Main Menu",
                    callback_data="main_menu"
                )
            )

            await callback.message.edit_text(
                text=text,
                reply_markup=keyboard.as_markup(),
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Error message failed",
                        user_id=callback.from_user.id,
                        error=str(e))

    async def show_warning_message(
        self,
        callback: types.CallbackQuery,
        message: str,
        continue_callback: Optional[str] = None,
        cancel_callback: str = "main_menu"
    ) -> None:
        """
        Show warning message to user.

        Args:
            callback: Telegram callback query
            message: Warning message
            continue_callback: Callback to continue despite warning
            cancel_callback: Callback to cancel
        """
        try:
            text = f"⚠️ <b>Warning</b>\n\n{message}"

            keyboard = InlineKeyboardBuilder()

            if continue_callback:
                keyboard.add(
                    types.InlineKeyboardButton(
                        text="⚠️ Continue Anyway",
                        callback_data=continue_callback
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="🔙 Go Back",
                    callback_data=cancel_callback
                )
            )

            await callback.message.edit_text(
                text=text,
                reply_markup=keyboard.as_markup(),
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Warning message failed",
                        user_id=callback.from_user.id,
                        error=str(e))

    async def show_info_message(
        self,
        callback: types.CallbackQuery,
        title: str,
        message: str,
        action_button: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Show informational message to user.

        Args:
            callback: Telegram callback query
            title: Message title
            message: Information message
            action_button: Optional action button
        """
        try:
            text = f"ℹ️ <b>{title}</b>\n\n{message}"

            keyboard = InlineKeyboardBuilder()

            if action_button:
                keyboard.add(
                    types.InlineKeyboardButton(
                        text=action_button["text"],
                        callback_data=action_button["callback"]
                    )
                )

            keyboard.add(
                types.InlineKeyboardButton(
                    text="✅ Got it",
                    callback_data="main_menu"
                )
            )

            await callback.message.edit_text(
                text=text,
                reply_markup=keyboard.as_markup(),
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error("Info message failed",
                        user_id=callback.from_user.id,
                        error=str(e))

    async def get_pending_operation(self, operation_id: str) -> Optional[Dict[str, Any]]:
        """Get pending operation details."""
        return self.pending_operations.get(operation_id)

    async def complete_operation(self, operation_id: str) -> bool:
        """Mark operation as completed and remove from pending."""
        if operation_id in self.pending_operations:
            del self.pending_operations[operation_id]
            return True
        return False

    def _generate_confirmation_message(self, operation: str, details: Dict[str, Any]) -> tuple:
        """Generate confirmation message based on operation type."""
        if operation == "start_copy_trading":
            emoji = "🚀"
            leader = details.get('leader_address', 'Unknown')
            ratio = details.get('copy_ratio', '0')
            text = f"Start copying trades from leader:\n"
            text += f"👤 Leader: {leader[:6]}...{leader[-4:]}\n"
            text += f"📊 Copy Ratio: {ratio}%\n"
            text += f"\n⚠️ This will begin copying all trades from this leader."

        elif operation == "stop_copy_trading":
            emoji = "⏹️"
            leader = details.get('leader_address', 'Unknown')
            text = f"Stop copying trades from leader:\n"
            text += f"👤 Leader: {leader[:6]}...{leader[-4:]}\n"
            text += f"\n⚠️ This will stop all copy trading for this leader."

        elif operation == "close_position":
            emoji = "📉"
            symbol = details.get('symbol', 'Unknown')
            size = details.get('size', '0')
            text = f"Close position:\n"
            text += f"💎 Symbol: {symbol}\n"
            text += f"📊 Size: {size}\n"
            text += f"\n⚠️ This will close your entire position."

        elif operation == "update_settings":
            emoji = "⚙️"
            setting_name = details.get('setting', 'Unknown')
            new_value = details.get('value', 'Unknown')
            text = f"Update setting:\n"
            text += f"🔧 Setting: {setting_name}\n"
            text += f"📝 New Value: {new_value}\n"
            text += f"\n⚠️ This will change your trading configuration."

        elif operation == "withdraw_funds":
            emoji = "💰"
            amount = details.get('amount', '0')
            address = details.get('address', 'Unknown')
            text = f"Withdraw funds:\n"
            text += f"💵 Amount: ${amount}\n"
            text += f"📍 To: {address[:6]}...{address[-4:]}\n"
            text += f"\n⚠️ This action cannot be undone."

        else:
            emoji = "⚠️"
            text = f"Execute operation: {operation}\n\n"
            for key, value in details.items():
                formatted_key = key.replace('_', ' ').title()
                text += f"• {formatted_key}: {value}\n"

        return text, emoji

    def _create_progress_bar(self, percentage: int, length: int = 10) -> str:
        """Create a visual progress bar."""
        filled_length = int(length * percentage / 100)
        bar = "█" * filled_length + "░" * (length - filled_length)
        return f"[{bar}]"

    async def cleanup_old_operations(self, max_age_hours: int = 24):
        """Clean up old pending operations."""
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=max_age_hours)
            expired_ops = [
                op_id for op_id, op_data in self.pending_operations.items()
                if op_data['timestamp'] < cutoff_time
            ]

            for op_id in expired_ops:
                del self.pending_operations[op_id]

            if expired_ops:
                logger.info("Cleaned up expired operations", count=len(expired_ops))

        except Exception as e:
            logger.error("Operation cleanup failed", error=str(e))

    async def send_async_feedback(
        self,
        user_id: int,
        feedback_type: str,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Send asynchronous feedback via notification system.

        Used for operations that complete in the background.
        """
        try:
            if feedback_type == FeedbackType.SUCCESS:
                await self.notification_manager.send_notification(
                    user_id=user_id,
                    notification_type="system_success",
                    title="✅ Operation Completed",
                    message=message,
                    priority="medium",
                    metadata=details or {}
                )

            elif feedback_type == FeedbackType.ERROR:
                await self.notification_manager.send_notification(
                    user_id=user_id,
                    notification_type="system_error",
                    title="❌ Operation Failed",
                    message=message,
                    priority="high",
                    metadata=details or {}
                )

            elif feedback_type == FeedbackType.WARNING:
                await self.notification_manager.send_notification(
                    user_id=user_id,
                    notification_type="system_warning",
                    title="⚠️ Warning",
                    message=message,
                    priority="medium",
                    metadata=details or {}
                )

        except Exception as e:
            logger.error("Async feedback failed",
                        user_id=user_id,
                        feedback_type=feedback_type,
                        error=str(e))