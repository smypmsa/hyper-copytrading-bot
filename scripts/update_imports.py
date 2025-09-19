#!/usr/bin/env python3
"""
Script to update imports after Telegram module reorganization.
"""

import os
import re
from pathlib import Path

# Import mappings from old to new structure
IMPORT_MAPPINGS = {
    # Core imports
    "from .decorators import": "from ..core.decorators import",
    "from .response_manager import": "from ..core.response_manager import",
    "from .handler_coordinator import": "from ..core.handler_coordinator import",
    "from .state_manager import": "from ..core.state_manager import",

    # UI imports
    "from .keyboards import": "from ..ui.keyboards import",
    "from .ui_components import": "from ..ui.ui_components import",
    "from .states import": "from ..ui.states import",

    # Utilities imports
    "from .feedback_system import": "from ..utils.feedback_system import",
}

def update_file_imports(file_path: Path):
    """Update imports in a single file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        original_content = content

        # Apply mappings
        for old_import, new_import in IMPORT_MAPPINGS.items():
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
    """Update all imports in the telegram package."""
    telegram_path = Path("src/telegram")

    if not telegram_path.exists():
        print("Error: src/telegram directory not found")
        return

    updated_files = 0
    total_files = 0

    # Update all Python files in handlers
    for py_file in telegram_path.rglob("*.py"):
        if py_file.name == "__init__.py":
            continue

        total_files += 1
        if update_file_imports(py_file):
            updated_files += 1

    print(f"\nImport update complete:")
    print(f"Total files processed: {total_files}")
    print(f"Files updated: {updated_files}")

if __name__ == "__main__":
    main()