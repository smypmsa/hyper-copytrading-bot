"""
Tests for utility modules.
"""
import pytest
import os
import tempfile
from unittest.mock import patch, mock_open

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from utils.config import TradingConfig


class TestUtilsConfig:
    """Test configuration utilities"""

    def test_trading_config_defaults(self):
        """Test TradingConfig default values"""
        config = TradingConfig()

        assert config.max_position_size == 1000.0

    def test_trading_config_custom_values(self):
        """Test TradingConfig with custom values"""
        config = TradingConfig(
            max_position_size=500.0
        )

        assert config.max_position_size == 500.0

    def test_trading_config_validation(self):
        """Test TradingConfig validation"""
        # Valid config should work
        config = TradingConfig(max_position_size=100.0)
        assert config.max_position_size == 100.0

        # Test with different data types
        config = TradingConfig(max_position_size=int(200))
        assert config.max_position_size == 200.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])