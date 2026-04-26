#!/usr/bin/env python3
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from apscheduler.schedulers.blocking import BlockingScheduler
from automator import run_for_user

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fb-scheduler")

BASE_DIR = Path(__file__).resolve().parent
USERS_DIR = BASE_DIR / "users"

def start_multi_scheduler():
    scheduler = BlockingScheduler()
    found_tasks = False

    if not USERS_DIR.exists():
        logger.error("Users directory does not exist.")
        return

    for user_folder in USERS_DIR.iterdir():
        if not user_folder.is_dir(): continue
        
        sched_file = user_folder / "schedule.json"
        if not sched_file.exists(): continue

        try:
            with open(sched_file) as f:
                data = json.load(f)
                for task in data.get("tasks", []):
                    run_at = datetime.strptime(task["run_at"], "%Y-%m-%d %H:%M:%S")
                    if run_at > datetime.now():
                        logger.info(f"Scheduling task for '{user_folder.name}' at {task['run_at']}")
                        scheduler.add_job(run_for_user, 'date', run_date=run_at, args=[user_folder.name])
                        found_tasks = True
                    else:
                        logger.warning(f"Task for {user_folder.name} in the past ({task['run_at']}). Skipping.")
        except Exception as e:
            logger.error(f"Error loading schedule for {user_folder.name}: {e}")

    if found_tasks:
        logger.info("Multi-user scheduler is running. Monitoring schedules...")
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped.")
    else:
        logger.info("No future tasks found in any user folders.")

if __name__ == "__main__":
    start_multi_scheduler()
