#!/usr/bin/env python3
"""
Deployment validation script for production readiness checks
"""

import asyncio
import sys
import os
import argparse
from pathlib import Path

# Add src to path so we can import our modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from database.manager import DatabaseManager
from deployment.deployment_validator import DeploymentValidator, DeploymentValidationReport
from utils.logging import get_logger

logger = get_logger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="Validate deployment readiness")
    parser.add_argument("--environment", default="production", choices=["production", "staging", "development"],
                       help="Target environment")
    parser.add_argument("--deployment-id", help="Deployment ID for tracking")
    parser.add_argument("--output", help="Output file for validation report")
    parser.add_argument("--fail-on-warnings", action="store_true",
                       help="Treat warnings as failures")
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="Verbose output")

    args = parser.parse_args()

    if args.verbose:
        import structlog
        structlog.configure(
            processors=[
                structlog.dev.ConsoleRenderer(),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(20),  # INFO level
            logger_factory=structlog.WriteLoggerFactory(),
            cache_logger_on_first_use=True,
        )

    print(f"🚀 Starting deployment validation for {args.environment} environment")
    print("=" * 60)

    try:
        # Initialize database manager
        db_path = os.getenv("DATABASE_PATH", "hyperliquid_bot.db")
        db_manager = DatabaseManager(db_path)
        await db_manager.initialize()

        # Initialize deployment validator
        validator = DeploymentValidator(
            database_manager=db_manager,
            environment=args.environment
        )

        # Run validation
        report = await validator.run_full_validation(args.deployment_id)

        # Print results
        print_validation_results(report, args.verbose)

        # Save report if requested
        if args.output:
            await validator.save_validation_report(report, args.output)
            print(f"\n📄 Validation report saved to: {args.output}")

        # Determine exit code
        if report.overall_status == "fail":
            print(f"\n❌ DEPLOYMENT VALIDATION FAILED")
            return 1
        elif report.overall_status == "warning" and args.fail_on_warnings:
            print(f"\n⚠️ DEPLOYMENT VALIDATION FAILED (warnings treated as failures)")
            return 1
        elif report.overall_status == "warning":
            print(f"\n⚠️ DEPLOYMENT VALIDATION PASSED WITH WARNINGS")
            return 0
        else:
            print(f"\n✅ DEPLOYMENT VALIDATION PASSED")
            return 0

    except Exception as e:
        logger.error("Deployment validation failed", error=str(e))
        print(f"\n💥 DEPLOYMENT VALIDATION ERROR: {str(e)}")
        return 1

    finally:
        if 'db_manager' in locals():
            await db_manager.close()


def print_validation_results(report: DeploymentValidationReport, verbose: bool = False):
    """Print validation results in a formatted way"""
    print(f"\n📊 VALIDATION SUMMARY")
    print(f"Deployment ID: {report.deployment_id}")
    print(f"Environment: {report.environment}")
    print(f"Validation Time: {report.validation_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"Overall Status: {get_status_emoji(report.overall_status)} {report.overall_status.upper()}")

    summary = report.summary
    print(f"\nTotal Checks: {summary['total_checks']}")
    print(f"✅ Passed: {summary['passed_checks']}")
    print(f"⚠️ Warnings: {summary['warning_checks']}")
    print(f"❌ Failed: {summary['failed_checks']}")
    print(f"Success Rate: {summary['success_rate']:.1%}")

    # Print category breakdown
    print(f"\n📋 CATEGORY BREAKDOWN")
    for category, counts in summary['categories'].items():
        if category:  # Skip empty category names
            total = counts['pass'] + counts['warning'] + counts['fail']
            status = "❌" if counts['fail'] > 0 else "⚠️" if counts['warning'] > 0 else "✅"
            print(f"{status} {category}: {counts['pass']}/{total} passed")

    # Print detailed results if verbose or if there are failures
    if verbose or summary['failed_checks'] > 0 or summary['warning_checks'] > 0:
        print(f"\n🔍 DETAILED RESULTS")

        current_category = None
        for result in report.validation_results:
            if result.category != current_category:
                current_category = result.category
                if current_category:
                    print(f"\n--- {current_category} ---")

            status_emoji = get_status_emoji(result.status)
            print(f"{status_emoji} {result.check_name}: {result.message}")

            if verbose and result.details:
                for key, value in result.details.items():
                    print(f"    {key}: {value}")


def get_status_emoji(status: str) -> str:
    """Get emoji for status"""
    return {
        "pass": "✅",
        "warning": "⚠️",
        "fail": "❌"
    }.get(status, "❓")


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)