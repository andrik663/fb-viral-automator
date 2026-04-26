#!/usr/bin/env python3
"""
FB Viral Automator - Unified Scheduler
Handles both legacy user-based scheduling and new pipeline automation
"""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logging.basicConfig(
    level=logging.INFO, 
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("fb-scheduler")

BASE_DIR = Path(__file__).resolve().parent
USERS_DIR = BASE_DIR / "users"
CONFIG_FILE = BASE_DIR / "config.json"


def load_config():
    """Load configuration from JSON file"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


# ==========================================
# LEGACY: User-based scheduling
# ==========================================

def run_for_user(user_name: str):
    """Run automator for a specific user (legacy support)"""
    try:
        from automator import run_for_user as legacy_run
        legacy_run(user_name)
    except ImportError:
        logger.error("Legacy automator not available")


def load_user_schedules(scheduler: BlockingScheduler) -> int:
    """Load user-based schedules from users directory"""
    found_tasks = 0
    
    if not USERS_DIR.exists():
        logger.info("Users directory does not exist. Skipping user schedules.")
        return found_tasks
    
    for user_folder in USERS_DIR.iterdir():
        if not user_folder.is_dir():
            continue
        
        sched_file = user_folder / "schedule.json"
        if not sched_file.exists():
            continue
        
        try:
            with open(sched_file) as f:
                data = json.load(f)
                for task in data.get("tasks", []):
                    run_at = datetime.strptime(task["run_at"], "%Y-%m-%d %H:%M:%S")
                    if run_at > datetime.now():
                        logger.info(f"Scheduling legacy task for '{user_folder.name}' at {task['run_at']}")
                        scheduler.add_job(
                            run_for_user, 
                            'date', 
                            run_date=run_at, 
                            args=[user_folder.name],
                            id=f"legacy_{user_folder.name}_{task['run_at']}"
                        )
                        found_tasks += 1
        except Exception as e:
            logger.error(f"Error loading schedule for {user_folder.name}: {e}")
    
    return found_tasks


# ==========================================
# NEW: Pipeline automation scheduling
# ==========================================

def run_pipeline_discovery():
    """Run the discovery phase of the pipeline"""
    logger.info("Running scheduled discovery...")
    
    try:
        from pipeline import PipelineOrchestrator
        
        config = load_config()
        mock_mode = config.get("pipeline", {}).get("mock_mode", False)
        
        orchestrator = PipelineOrchestrator(mock_mode=mock_mode)
        result = orchestrator.run_discovery_only(
            max_trends=config.get("pipeline", {}).get("max_trends_per_run", 5)
        )
        
        logger.info(f"Discovery complete: {result.scripts_generated} scripts generated")
        
    except Exception as e:
        logger.error(f"Pipeline discovery error: {e}")


def run_pipeline_full():
    """Run the full 4-phase pipeline"""
    logger.info("Running scheduled full pipeline...")
    
    try:
        from pipeline import PipelineOrchestrator
        
        config = load_config()
        mock_mode = config.get("pipeline", {}).get("mock_mode", False)
        
        orchestrator = PipelineOrchestrator(mock_mode=mock_mode)
        result = orchestrator.run_full_pipeline()
        
        logger.info(f"Pipeline complete: {result.posts_scheduled} posts scheduled")
        
    except Exception as e:
        logger.error(f"Pipeline error: {e}")


def run_publish_scheduled():
    """Publish all scheduled posts that are due"""
    logger.info("Publishing scheduled posts...")
    
    try:
        from pipeline import PipelineOrchestrator
        
        orchestrator = PipelineOrchestrator()
        results = orchestrator.publish_scheduled_posts()
        
        published = sum(1 for r in results if r.status == "published")
        logger.info(f"Published {published} posts")
        
    except Exception as e:
        logger.error(f"Publish error: {e}")


def run_analytics_fetch():
    """Fetch analytics and update AI learning"""
    logger.info("Fetching analytics...")
    
    try:
        from pipeline import PipelineOrchestrator
        
        orchestrator = PipelineOrchestrator()
        orchestrator.fetch_analytics()
        
        logger.info("Analytics updated")
        
    except Exception as e:
        logger.error(f"Analytics error: {e}")


def setup_pipeline_schedules(scheduler: BlockingScheduler) -> int:
    """Setup automated pipeline schedules"""
    found_jobs = 0
    config = load_config()
    
    pipeline_config = config.get("pipeline", {})
    trends_config = config.get("trends", {})
    
    # Skip if pipeline is disabled
    if not trends_config.get("enabled", True):
        logger.info("Pipeline automation is disabled")
        return found_jobs
    
    # 1. Discovery job - runs every N hours to find new trends
    refresh_hours = trends_config.get("refresh_interval_hours", 6)
    scheduler.add_job(
        run_pipeline_discovery,
        IntervalTrigger(hours=refresh_hours),
        id="pipeline_discovery",
        name="Trend Discovery",
        replace_existing=True
    )
    logger.info(f"Scheduled: Discovery every {refresh_hours} hours")
    found_jobs += 1
    
    # 2. Full pipeline job - runs daily at optimal times
    # Morning run (9 AM)
    scheduler.add_job(
        run_pipeline_full,
        CronTrigger(hour=9, minute=0),
        id="pipeline_full_morning",
        name="Full Pipeline (Morning)",
        replace_existing=True
    )
    logger.info("Scheduled: Full pipeline at 9:00 AM")
    found_jobs += 1
    
    # Evening run (6 PM)
    scheduler.add_job(
        run_pipeline_full,
        CronTrigger(hour=18, minute=0),
        id="pipeline_full_evening",
        name="Full Pipeline (Evening)",
        replace_existing=True
    )
    logger.info("Scheduled: Full pipeline at 6:00 PM")
    found_jobs += 1
    
    # 3. Publish check - runs every 15 minutes to publish due posts
    scheduler.add_job(
        run_publish_scheduled,
        IntervalTrigger(minutes=15),
        id="pipeline_publish",
        name="Publish Check",
        replace_existing=True
    )
    logger.info("Scheduled: Publish check every 15 minutes")
    found_jobs += 1
    
    # 4. Analytics fetch - runs every 4 hours
    scheduler.add_job(
        run_analytics_fetch,
        IntervalTrigger(hours=4),
        id="pipeline_analytics",
        name="Analytics Fetch",
        replace_existing=True
    )
    logger.info("Scheduled: Analytics every 4 hours")
    found_jobs += 1
    
    return found_jobs


# ==========================================
# Main Scheduler
# ==========================================

def start_unified_scheduler():
    """Start the unified scheduler with all job types"""
    scheduler = BlockingScheduler()
    
    logger.info("=" * 60)
    logger.info("FB VIRAL AUTOMATOR - UNIFIED SCHEDULER")
    logger.info("=" * 60)
    
    # Load legacy user schedules
    legacy_tasks = load_user_schedules(scheduler)
    if legacy_tasks > 0:
        logger.info(f"Loaded {legacy_tasks} legacy user tasks")
    
    # Setup pipeline automation
    pipeline_jobs = setup_pipeline_schedules(scheduler)
    logger.info(f"Configured {pipeline_jobs} pipeline automation jobs")
    
    total_jobs = len(scheduler.get_jobs())
    
    if total_jobs > 0:
        logger.info("=" * 60)
        logger.info(f"Scheduler running with {total_jobs} total jobs")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 60)
        
        # Print all scheduled jobs
        for job in scheduler.get_jobs():
            logger.info(f"  - {job.name}: Next run at {job.next_run_time}")
        
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped.")
    else:
        logger.info("No jobs configured. Exiting.")


# Legacy function for backward compatibility
def start_multi_scheduler():
    """Legacy function - redirects to unified scheduler"""
    start_unified_scheduler()


if __name__ == "__main__":
    start_unified_scheduler()
