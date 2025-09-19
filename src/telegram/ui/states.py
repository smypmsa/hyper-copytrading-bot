"""
FSM states for Telegram bot handlers
"""

from aiogram.fsm.state import State, StatesGroup


class RegistrationStates(StatesGroup):
    """States for user registration flow"""

    waiting_for_wallet_address = State()
    waiting_for_api_key = State()
    waiting_for_secret_key = State()
    waiting_for_confirmation = State()


class LeaderSetupStates(StatesGroup):
    """States for leader setup flow"""

    waiting_for_address = State()
    waiting_for_ratio = State()
    waiting_for_confirmation = State()


class SettingsStates(StatesGroup):
    """States for settings modification flow"""

    waiting_for_max_position_size = State()
    waiting_for_take_profit = State()
    waiting_for_stop_loss = State()
    waiting_for_max_daily_loss = State()
    waiting_for_max_leverage = State()


class WalletStates(StatesGroup):
    """States for wallet management flow"""

    waiting_for_new_api_key = State()
    waiting_for_new_secret_key = State()


class NavigationStates(StatesGroup):
    """States for navigation flow and context preservation"""

    in_hub_main = State()
    in_hub_wallet = State()
    in_hub_settings = State()
    in_hub_copytrade = State()
    in_hub_copycontrol = State()
    in_hub_status = State()
    in_hub_help = State()
    in_hub_register = State()
