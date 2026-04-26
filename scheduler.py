#!/usr/bin/env python3
"""
FB Viral Scheduler — Schedule your video uploads at specific times.
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from apscheduler.schedulers.blocking import BlockingScheduler
from automator import main as run_automation

# Logging setup
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fb-scheduler")

BASE_DIR = Path(__file__).resolve().parent

def load_schedule():
    sched_path = BASE_DIR / "schedule.json"
    if not sched_path.exists():
        # Create a default template if not exists
        default_sched = {
            "tasks": [
                {
                    "run_at": "2026-04-26 14:00:00",
                    "description": "Daily viral post"
                }
            ]
        }
        with open(sched_path, "w") as f:
            json.dump(default_sched, f, indent=2)
        return default_sched
    
    with open(sched_path) as f:
        return json.load(f)

def start_scheduler():
    config = load_schedule()
    scheduler = BlockingScheduler()
    
    tasks = config.get("tasks", [])
    if not tasks:
        logger.warning("No tasks found in schedule.json")
        return

    for task in tasks:
        run_at_str = task.get("run_at")
        try:
            run_at = datetime.strptime(run_at_str, "%Y-%m-%d %H:%M:%S")
            if run_at < datetime.now():
                logger.warning(f"Skipping task '{task.get('description')}' because {run_at_str} is in the past.")
                continue
            
            logger.info(f"Scheduling task: {task.get('description')} for {run_at_str}")
            scheduler.add_job(run_automation, 'date', run_date=run_at)
        except ValueError:
            logger.error(f"Invalid date format for task: {run_at_str}. Use YYYY-MM-DD HH:MM:SS")

    if not scheduler.get_jobs():
        logger.error("No valid future tasks to schedule. Exiting.")
        return

    logger.info("Scheduler started. Waiting for tasks...")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")

if __name__ == "__main__":
    start_scheduler()
