"""
Centralized text constants for Telegram bot UI.

This module contains all user-facing text to enable easy updates,
translations, and consistent messaging across the bot.
"""



class UIText:
    """Centralized user interface text constants"""

    # =================== MAIN MENU ===================
    MAIN_WELCOME_REGISTERED = """🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome back, {username}!

Copy trades from successful traders automatically."""

    MAIN_WELCOME_NEW_USER = """🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

Copy trades from successful traders automatically.
Register to get started."""

    MAIN_WELCOME_FALLBACK = """🤖 <b>Hyperliquid Copy Trading Bot</b>

Welcome {username}!

Copy trades from successful traders automatically.

<b>Commands:</b>
• /register - Create account
• /help - Show help

Type /register to get started."""

    # =================== REGISTRATION ===================
    REGISTRATION_START = """🔐 <b>Account Registration</b>

Let's set up your account for copy trading.

<b>Step 1: Wallet Address</b>
Please enter your Hyperliquid wallet address:

Example: <code>0x1234567890abcdef1234567890abcdef12345678</code>"""

    REGISTRATION_API_KEY_STEP = """✅ Wallet address saved!

<b>Step 2: API Key</b>
Please enter your Hyperliquid API key:

Example: <code>0x1234567890abcdef...</code>"""

    REGISTRATION_SECRET_KEY_STEP = """✅ API key saved!

<b>Step 3: Secret Key</b>
Please enter your Hyperliquid secret key:

Example: <code>0xabcdef1234567890...</code>"""

    REGISTRATION_CONFIRMATION = """✅ <b>Confirm Registration</b>

<b>Your Details:</b>
• Wallet: <code>{wallet_masked}</code>
• API Key: <code>Configured</code>
• Secret Key: <code>Configured</code>

⚠️ <b>Important:</b> Your keys will be encrypted and stored securely.

Type <b>CONFIRM</b> to complete registration or <b>CANCEL</b> to abort:"""

    REGISTRATION_SUCCESS = """🎉 <b>Registration Complete!</b>

Your account has been created successfully!
Your API keys are encrypted and stored securely.

<b>Next Steps:</b>
• Use /settings to configure your trading preferences
• Use /copytrade to add leaders to follow
• Use /status to check your account status"""

    REGISTRATION_ALREADY_EXISTS = """✅ <b>Already Registered</b>

You're already registered and ready to use the bot!"""

    REGISTRATION_CANCELLED = """❌ <b>Registration Cancelled</b>

You can start registration again anytime."""

    # =================== SETTINGS ===================
    SETTINGS_HEADER = """<b>Trading Settings</b>

Configure your risk management and trading parameters.

Adjust these settings to match your trading strategy."""

    SETTINGS_TAKE_PROFIT_MENU = """<b>Take Profit Setting</b>

Select your take profit percentage or enter a custom value.

This sets automatic profit-taking when trades reach the target."""

    SETTINGS_STOP_LOSS_MENU = """<b>Stop Loss Setting</b>

Select your stop loss percentage or enter a custom value.

This sets automatic loss-cutting when trades move against you."""

    SETTINGS_MAX_POSITION_MENU = """<b>Max Position Size</b>

Set the maximum position size for copy trades.

Select a preset value or enter a custom amount."""

    SETTINGS_CUSTOM_TAKE_PROFIT = """<b>Custom Take Profit</b>

Enter your custom take profit percentage (1-100).

Example: 15 (for 15% profit target)

Type your percentage value:"""

    SETTINGS_CUSTOM_STOP_LOSS = """<b>Custom Stop Loss</b>

Enter your custom stop loss percentage (1-100).

Example: 8 (for 8% loss limit)

Type your percentage value:"""

    SETTINGS_CUSTOM_MAX_POSITION = """<b>Custom Max Position Size</b>

Enter your custom maximum USD amount per position.

Example: 1000 (for $1,000 max per trade)

Type your amount:"""

    SETTING_UPDATED_SUCCESS = "✅ {setting} updated to {value}"

    # =================== COPY TRADING ===================
    COPYTRADE_REDIRECT = """📊 <b>Copy Trading</b>

Access your copy trading management through the interface below:"""

    COPYTRADE_ADD_LEADER = """➕ <b>Add New Leader</b>

Enter the Hyperliquid wallet address of the trader you want to copy.

<b>Address Format:</b>
<code>0x1234567890abcdef1234567890abcdef12345678</code>

⚠️ Make sure this is a verified professional trader address."""

    COPYTRADE_SELECT_RATIO = """📊 <b>Select Copy Ratio</b>

<b>Leader Address:</b> <code>{address_masked}</code>

Choose what percentage of this leader's position size you want to copy:"""

    COPYTRADE_VIEW_LEADERS_EMPTY = """📋 <b>Your Leaders</b>

View all traders you are currently copying.

❌ <b>No Leaders Added</b>

You haven't added any leaders yet.
Use 'Add Leader' to start copy trading."""

    COPYTRADE_VIEW_LEADERS_HEADER = """📋 <b>Your Leaders</b>

All traders you are currently copying:

"""

    COPYTRADE_EDIT_LEADERS_EMPTY = """✏️ <b>Edit Leaders</b>

Modify settings for your copy trading leaders.

❌ <b>No Leaders Found</b>

Add some leaders first to manage them."""

    COPYTRADE_EDIT_LEADERS_HEADER = """✏️ <b>Edit Leaders</b>

Select a leader to modify their copy trading settings.

Active: Currently copying trades
Inactive: Trading paused"""

    COPYTRADE_LEADER_MANAGEMENT = """👤 <b>Leader Management</b>

<b>Leader Details:</b>
• Name: <code>{name}</code>
• Address: <code>{address_masked}</code>
• Copy Ratio: <code>{ratio:.1f}%</code>
• Status: <code>{status}</code>
• Created: <code>{created_at}</code>

Select an action:"""

    COPYTRADE_LEADER_ADDED_SUCCESS = """✅ <b>Leader Added Successfully!</b>

<b>Address:</b> <code>{address_masked}</code>
<b>Copy Ratio:</b> <code>{ratio:.1f}%</code>
<b>Status:</b> <code>Inactive</code>

🎉 Leader added to your list!
Use <b>Control Room → Start Copy Trading</b> to activate."""

    COPYTRADE_LEADER_ADDED_FAILED = """❌ <b>Failed to Add Leader</b>

Unable to create subscription. Please try again later."""

    COPYTRADE_RATIO_UPDATED_SUCCESS = """✅ <b>Copy Ratio Updated!</b>

Leader: <code>{name}</code>
New ratio: <code>{ratio:.1f}%</code>"""

    COPYTRADE_LEADER_REMOVED_SUCCESS = """✅ <b>Leader Removed</b>

Successfully removed <b>{name}</b> from your leaders list."""

    COPYTRADE_REMOVE_CONFIRMATION = """🗑️ <b>Remove Leader</b>

Are you sure you want to remove this leader?

<b>Leader:</b> {name}
<b>Address:</b> <code>{address_masked}</code>

⚠️ <b>This action cannot be undone.</b>"""

    # =================== STATUS & MONITORING ===================
    STATUS_HEADER = """📈 <b>Trading Status</b>

<b>Account:</b> {account_status}
<b>Registered:</b> {registration_date}
<b>Leaders:</b> {active_leaders}/{total_leaders} active
<b>Copy Trading:</b> {trading_status}

<b>System Status:</b> All systems operational"""

    STATUS_REFRESHED = """📈 <b>Account Status</b> ⚡ <i>Refreshed</i>

Overview of your trading account and copy trading activity.

<b>Account:</b> {account_status}
<b>Registration:</b> {registration_date}
<b>Active Leaders:</b> {active_leaders} of {total_leaders}
<b>Copy Trading:</b> {trading_status}

<b>System:</b> All services operational"""

    STATUS_DETAILS = """📈 <b>Account Status Details</b>

Complete overview of your account configuration and settings.

<b>Account Information:</b>
• Telegram ID: <code>{telegram_id}</code>
• Username: <code>{username}</code>
• Wallet: <code>{wallet_masked}</code>
• Registration: <code>{registration_date}</code>
• Status: <code>{account_status}</code>

<b>API Configuration:</b>
• API Key: <code>{api_key_status}</code>
• Secret Key: <code>{secret_key_status}</code>

<b>Copy Trading Status:</b>
• Total Leaders: <code>{total_leaders}</code>
• Active Leaders: <code>{active_leaders}</code>
• Trading Status: <code>{trading_status}</code>

<b>Risk Management:</b>
• Max Position: <code>${max_position}</code>
• Max Daily Loss: <code>${max_daily_loss}</code>
• Max Leverage: <code>{max_leverage}x</code>"""

    # =================== HELP ===================
    HELP_TEXT = """📚 <b>Help - Copy Trading Bot</b>

<b>Commands:</b>
• /register - Create account with API key
• /status - View current status
• /help - Show this help

<b>Getting Started:</b>
1. Use /register to create account
2. Add your Hyperliquid API key
3. Set up copy trading

Ready for copy trading on Hyperliquid."""

    # =================== ERRORS & VALIDATIONS ===================
    ERROR_INVALID_WALLET_ADDRESS = """❌ Invalid wallet address format. Please try again:"""

    ERROR_INVALID_API_KEY = """❌ Invalid API key format. Please try again:"""

    ERROR_INVALID_SECRET_KEY = """❌ Invalid secret key format. Please try again:"""

    ERROR_INVALID_ADDRESS_FORMAT = """❌ <b>Invalid Address Format</b>

Address must be a valid Ethereum address starting with 0x and 42 characters long.

<b>Example:</b> <code>0x1234567890abcdef1234567890abcdef12345678</code>

Please try again:"""

    ERROR_LEADER_ALREADY_EXISTS = """❌ <b>Leader Already Added</b>

You already have this leader in your list:
<code>{address_masked}</code>

Please try a different address:"""

    ERROR_TAKE_PROFIT_VALIDATION = """❌ Take profit must be between 1-100%. Please try again:"""

    ERROR_STOP_LOSS_VALIDATION = """❌ Stop loss must be between 1-100%. Please try again:"""

    ERROR_POSITION_SIZE_VALIDATION = """❌ Position size must be greater than 0. Please try again:"""

    ERROR_POSITION_SIZE_TOO_LARGE = """❌ Position size too large (max $100,000). Please try again:"""

    ERROR_INVALID_NUMBER_FORMAT = """❌ Invalid number format. Please enter a valid {type}:"""

    ERROR_COPY_RATIO_VALIDATION = """❌ Copy ratio must be between 1 and 100 percent. Please try again:"""

    ERROR_CONFIRMATION_FORMAT = """❌ Please type <b>CONFIRM</b> to proceed or <b>CANCEL</b> to abort:"""

    # =================== USE INLINE INTERFACE ===================
    USE_INLINE_INTERFACE = """ℹ️ <b>Use Inline Interface</b>

Please use the button interface to add leaders.
Text-based commands are no longer supported."""


    # =================== SET COPY RATIOS ===================
    SET_COPY_RATIOS_EMPTY = """🎯 <b>Set Copy Ratios</b>

❌ <b>No leaders found</b>

Add some leaders first before setting ratios."""

    SET_COPY_RATIOS_HEADER = """🎯 <b>Set Copy Ratios</b>

"""

    EDIT_COPY_RATIO = """📊 <b>Edit Copy Ratio</b>

Leader: <code>{name}</code>
Current ratio: <code>{current_ratio:.1f}%</code>

Enter new copy ratio (1-100):"""

    # =================== BREADCRUMBS ===================
    BREADCRUMB_MAIN = "Main Menu"
    BREADCRUMB_WALLET = "Wallet"
    BREADCRUMB_SETTINGS = "Settings"
    BREADCRUMB_COPYTRADE = "Manage Leaders"
    BREADCRUMB_COPYCONTROL = "Control Room"
    BREADCRUMB_MONITOR = "Monitor"
    BREADCRUMB_STATUS = "Status"
    BREADCRUMB_HELP = "Help"
    BREADCRUMB_REGISTER = "Register"
    BREADCRUMB_ANALYTICS = "Analytics"

    @classmethod
    def format_text(cls, template: str, **kwargs) -> str:
        """Format text template with provided kwargs"""
        try:
            return template.format(**kwargs)
        except KeyError as e:
            # Log missing template variables but don't crash
            return template + f" [Missing: {e}]"

    @classmethod
    def get_breadcrumb_text(cls, section: str) -> str:
        """Get breadcrumb text for a section"""
        breadcrumb_map = {
            "main": cls.BREADCRUMB_MAIN,
            "wallet": cls.BREADCRUMB_WALLET,
            "settings": cls.BREADCRUMB_SETTINGS,
            "copytrade": cls.BREADCRUMB_COPYTRADE,
            "copycontrol": cls.BREADCRUMB_COPYCONTROL,
            "monitor": cls.BREADCRUMB_MONITOR,
            "status": cls.BREADCRUMB_STATUS,
            "help": cls.BREADCRUMB_HELP,
            "register": cls.BREADCRUMB_REGISTER,
            "analytics": cls.BREADCRUMB_ANALYTICS,
        }
        return breadcrumb_map.get(section, section.title())


class StatusText:
    """Status-specific text formatting utilities"""

    @staticmethod
    def format_account_status(is_active: bool) -> str:
        return "Active" if is_active else "Inactive"

    @staticmethod
    def format_trading_status(active_leaders: int) -> str:
        return "Running" if active_leaders > 0 else "Stopped"

    @staticmethod
    def format_api_key_status(has_key: bool) -> str:
        return "Configured" if has_key else "Not Configured"

    @staticmethod
    def mask_address(address: str) -> str:
        """Mask wallet address for display"""
        if not address or address == "Not set" or len(address) <= 10:
            return address
        return f"{address[:6]}...{address[-4:]}"


class ValidationText:
    """Validation message utilities"""

    @staticmethod
    def get_validation_error(field: str, constraint: str) -> str:
        """Get standardized validation error message"""
        error_templates = {
            "wallet_address": UIText.ERROR_INVALID_WALLET_ADDRESS,
            "api_key": UIText.ERROR_INVALID_API_KEY,
            "secret_key": UIText.ERROR_INVALID_SECRET_KEY,
            "take_profit": UIText.ERROR_TAKE_PROFIT_VALIDATION,
            "stop_loss": UIText.ERROR_STOP_LOSS_VALIDATION,
            "position_size": UIText.ERROR_POSITION_SIZE_VALIDATION,
            "copy_ratio": UIText.ERROR_COPY_RATIO_VALIDATION,
        }
        return error_templates.get(field, f"❌ Invalid {field}. Please try again:")


# Export main classes
__all__ = ["UIText", "StatusText", "ValidationText"]