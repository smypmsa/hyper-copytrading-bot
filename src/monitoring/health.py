"""
Health checker for system monitoring.
"""
import asyncio
from typing import Dict, Any
import structlog

logger = structlog.get_logger()


class HealthChecker:
    def __init__(self):
        self.services = ["database", "hyperliquid_api", "websocket", "telegram_bot"]

    async def check_all_services(self) -> Dict[str, Any]:
        """Check health of all services"""
        results = {}
        
        for service in self.services:
            results[service] = await self._check_service(service)
        
        overall_status = "healthy" if all(
            result["status"] == "healthy" 
            for result in results.values()
        ) else "unhealthy"
        
        return {
            "overall_status": overall_status,
            "services": results,
            "timestamp": asyncio.get_event_loop().time()
        }

    async def _check_service(self, service: str) -> Dict[str, Any]:
        """Check individual service health"""
        await asyncio.sleep(0.1)  # Simulate health check
        
        # Dummy implementation - all services healthy
        return {
            "status": "healthy",
            "latency_ms": 50,
            "last_check": asyncio.get_event_loop().time()
        }
