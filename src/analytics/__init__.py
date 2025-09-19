"""
Analytics module for copy trading bot.
"""

from .pnl_calculator import PnLCalculator
from .performance_analyzer import PerformanceAnalyzer
from .trade_aggregator import TradeAggregator

__all__ = [
    "PnLCalculator",
    "PerformanceAnalyzer",
    "TradeAggregator",
]