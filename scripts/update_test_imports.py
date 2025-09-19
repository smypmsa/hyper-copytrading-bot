#!/usr/bin/env python3
"""
Script to update test imports after Telegram module reorganization.
"""

import os
import re
from pathlib import Path

# Import mappings for test files
TEST_IMPORT_MAPPINGS = {
    "from src.telegram.basic_handlers import": "from src.telegram.handlers.basic_handlers import",
    "from src.telegram.settings_handlers import": "from src.telegram.handlers.settings_handlers import",
    "from src.telegram.wallet_handlers import": "from src.telegram.handlers.wallet_handlers import",
    "from src.telegram.copytrade_handlers import": "from src.telegram.handlers.copytrade_handlers import",
    "from src.telegram.copy_control_handlers import": "from src.telegram.handlers.copy_control_handlers import",
    "from src.telegram.navigation_handler import": "from src.telegram.handlers.navigation_handler import",
    "from src.telegram.analytics_handlers import": "from src.telegram.handlers.analytics_handlers import",
    "from src.telegram.monitoring_handlers import": "from src.telegram.handlers.monitoring_handlers import",
    "from src.telegram.keyboards import": "from src.telegram.ui.keyboards import",
    "from src.telegram.states import": "from src.telegram.ui.states import",
    "from src.telegram.decorators import": "from src.telegram.core.decorators import",
    "from src.telegram.response_manager import": "from src.telegram.core.response_manager import",
}

def update_test_file_imports(file_path: Path):
    """Update imports in a test file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        original_content = content

        # Apply mappings
        for old_import, new_import in TEST_IMPORT_MAPPINGS.items():
            content = content.replace(old_import, new_import)

        # Only write if content changed
        if content != original_content:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"Updated: {file_path}")
            return True

        return False

    except Exception as e:
        print(f"Error updating {file_path}: {e}")
        return False

def main():
    """Update all test imports."""
    tests_path = Path("tests")

    if not tests_path.exists():
        print("Error: tests directory not found")
        return

    updated_files = 0
    total_files = 0

    # Update all Python test files
    for py_file in tests_path.rglob("*.py"):
        total_files += 1
        if update_test_file_imports(py_file):
            updated_files += 1

    print(f"\nTest import update complete:")
    print(f"Total files processed: {total_files}")
    print(f"Files updated: {updated_files}")

if __name__ == "__main__":
    main()