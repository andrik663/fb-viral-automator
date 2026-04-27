#!/usr/bin/env python3
"""
FB Viral Automator - Pipeline Runner
Main entry point for running the autonomous content pipeline
"""

import argparse
import logging
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Setup logging
_LOG_DIR = Path(__file__).resolve().parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(str(_LOG_DIR / "pipeline.log")),
    ],
)
logger = logging.getLogger("pipeline-runner")


def setup_database():
    """Initialize database tables"""
    from pipeline import PipelineOrchestrator
    
    logger.info("Setting up database...")
    orchestrator = PipelineOrchestrator(mock_mode=True)
    
    if orchestrator.setup_database():
        logger.info("Database setup complete!")
        return True
    else:
        logger.error("Database setup failed!")
        return False


def run_full_pipeline(
    max_trends: int = 5,
    platforms: list = None,
    topics: list = None,
    mock: bool = False
):
    """Run the complete 4-phase pipeline"""
    from pipeline import PipelineOrchestrator
    
    logger.info("=" * 60)
    logger.info("FB VIRAL AUTOMATOR - AUTONOMOUS PIPELINE")
    logger.info("=" * 60)
    
    orchestrator = PipelineOrchestrator(mock_mode=mock)
    
    result = orchestrator.run_full_pipeline(
        max_trends=max_trends,
        platforms=platforms,
        force_topics=topics
    )
    
    logger.info("\n" + "=" * 60)
    logger.info("PIPELINE SUMMARY")
    logger.info("=" * 60)
    logger.info(f"Status: {result.status}")
    logger.info(f"Topics Discovered: {result.topics_discovered}")
    logger.info(f"Scripts Generated: {result.scripts_generated}")
    logger.info(f"Videos Created: {result.videos_created}")
    logger.info(f"Videos Validated: {result.videos_validated}")
    logger.info(f"Posts Scheduled: {result.posts_scheduled}")
    
    if result.errors:
        logger.warning(f"\nErrors ({len(result.errors)}):")
        for error in result.errors[:5]:
            logger.warning(f"  - {error}")
    
    return result


def run_discovery_only(
    max_trends: int = 5,
    platforms: list = None,
    topics: list = None
):
    """Run only trend discovery and script generation"""
    from pipeline import PipelineOrchestrator
    
    logger.info("Running Discovery Phase...")
    
    orchestrator = PipelineOrchestrator()
    result = orchestrator.run_discovery_only(
        max_trends=max_trends,
        platforms=platforms,
        force_topics=topics
    )
    
    logger.info(f"Discovered {result.trends_discovered} trends")
    logger.info(f"Generated {result.scripts_generated} scripts")
    
    return result


def publish_scheduled():
    """Publish all scheduled posts that are due"""
    from pipeline import PipelineOrchestrator
    
    logger.info("Publishing scheduled posts...")
    
    orchestrator = PipelineOrchestrator()
    results = orchestrator.publish_scheduled_posts()
    
    published = sum(1 for r in results if r.status == "published")
    failed = sum(1 for r in results if r.status == "failed")
    
    logger.info(f"Published: {published}, Failed: {failed}")
    
    return results


def fetch_analytics():
    """Fetch analytics and run feedback loop"""
    from pipeline import PipelineOrchestrator
    
    logger.info("Fetching analytics...")
    
    orchestrator = PipelineOrchestrator()
    orchestrator.fetch_analytics()
    
    logger.info("Analytics updated!")


def main():
    parser = argparse.ArgumentParser(
        description="FB Viral Automator - Autonomous Content Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run full pipeline with 5 trends
  python pipeline_runner.py run --trends 5
  
  # Run with specific topics
  python pipeline_runner.py run --topics "life hacks" "money tips"
  
  # Run in test/mock mode (no API calls)
  python pipeline_runner.py run --mock
  
  # Only discover trends and generate scripts
  python pipeline_runner.py discover --trends 10
  
  # Publish all scheduled posts
  python pipeline_runner.py publish
  
  # Fetch analytics and update AI learning
  python pipeline_runner.py analytics
  
  # Setup database
  python pipeline_runner.py setup-db
        """
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Run command
    run_parser = subparsers.add_parser("run", help="Run the full pipeline")
    run_parser.add_argument(
        "--trends", "-t",
        type=int,
        default=5,
        help="Maximum number of trends to process (default: 5)"
    )
    run_parser.add_argument(
        "--platforms", "-p",
        nargs="+",
        default=None,
        help="Target platforms (e.g., facebook tiktok youtube)"
    )
    run_parser.add_argument(
        "--topics",
        nargs="+",
        default=None,
        help="Force specific topics instead of scraping trends"
    )
    run_parser.add_argument(
        "--mock",
        action="store_true",
        help="Run in mock mode (no API calls)"
    )
    
    # Discover command
    discover_parser = subparsers.add_parser("discover", help="Run only discovery phase")
    discover_parser.add_argument("--trends", "-t", type=int, default=5)
    discover_parser.add_argument("--platforms", "-p", nargs="+", default=None)
    discover_parser.add_argument("--topics", nargs="+", default=None)
    
    # Publish command
    subparsers.add_parser("publish", help="Publish scheduled posts")
    
    # Analytics command
    subparsers.add_parser("analytics", help="Fetch analytics and run feedback loop")
    
    # Setup command
    subparsers.add_parser("setup-db", help="Setup database tables")
    
    args = parser.parse_args()
    
    if args.command == "run":
        run_full_pipeline(
            max_trends=args.trends,
            platforms=args.platforms,
            topics=args.topics,
            mock=args.mock
        )
    
    elif args.command == "discover":
        run_discovery_only(
            max_trends=args.trends,
            platforms=args.platforms,
            topics=args.topics
        )
    
    elif args.command == "publish":
        publish_scheduled()
    
    elif args.command == "analytics":
        fetch_analytics()
    
    elif args.command == "setup-db":
        setup_database()
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
