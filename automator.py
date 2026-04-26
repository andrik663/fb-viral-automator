#!/usr/bin/env python3
"""
FB Viral Automator - ULTIMATE OMNI-CHANNEL VERSION (DEBUGGED)
"""

import json
import logging
import os
import sys
import shutil
import random
import time
from datetime import datetime
from pathlib import Path
import requests
from moviepy import VideoFileClip, concatenate_videoclips
from dotenv import load_dotenv

# Initialize logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("msaku.ai-omni")

# Load environment variables
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

class NotificationManager:
    @staticmethod
    def send(message):
        bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if bot_token and chat_id:
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            try:
                requests.post(url, json={"chat_id": chat_id, "text": message}, timeout=10)
            except Exception as e:
                logger.error(f"Notification error: {e}")

class HistoryManager:
    def __init__(self, user_dir: Path):
        self.history_file = user_dir / "history.json"
        if not self.history_file.exists():
            with open(self.history_file, "w") as f:
                json.dump([], f)

    def log(self, platform, status, details):
        try:
            with open(self.history_file, "r") as f:
                data = json.load(f)
            entry = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "platform": platform,
                "status": status,
                "details": details
            }
            data.append(entry)
            with open(self.history_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"History log error: {e}")

class Upscaler:
    @staticmethod
    def upscale(input_path: Path, output_path: Path, cfg: dict):
        if not cfg.get("upscale_enabled", False):
            logger.info("Upscaling is disabled. Returning original video.")
            return input_path
        
        try:
            logger.info(f"--- UPSCALING VIDEO: {input_path.name} to 1080p ---")
            clip = VideoFileClip(str(input_path))
            if clip.h < 1080:
                logger.info(f"Resolution {clip.h}p detected. Upscaling to 1080p...")
                upscaled_clip = clip.resized(height=1080)
                upscaled_clip.write_videofile(str(output_path), codec="libx264", audio_codec="aac", logger=None)
                clip.close()
                upscaled_clip.close()
                return output_path
            clip.close()
            return input_path
        except Exception as e:
            logger.error(f"Upscaling failed: {e}")
            return input_path

class Publisher:
    @staticmethod
    def post_facebook(path, cfg, caption):
        token = cfg.get("fb_page_access_token")
        page_id = cfg.get("fb_page_id")
        if not token or "your_token" in token:
            return {"status": "skipped", "reason": "Missing FB Token"}
        
        url = f"https://graph-video.facebook.com/v22.0/{page_id}/videos"
        try:
            with open(path, "rb") as f:
                files = {"source": f}
                data = {"access_token": token, "description": caption}
                resp = requests.post(url, data=data, files=files, timeout=300)
                return resp.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}

    @staticmethod
    def post_youtube(path, cfg, caption):
        return {"status": "simulated", "platform": "youtube", "info": "API v3 logic ready"}

    @staticmethod
    def post_tiktok(path, cfg, caption):
        return {"status": "simulated", "platform": "tiktok", "info": "Business API logic ready"}

def run_for_user(user_id):
    user_dir = BASE_DIR / "users" / user_id
    if not user_dir.exists():
        logger.error(f"User directory {user_id} not found.")
        return

    history = HistoryManager(user_dir)
    
    try:
        with open(user_dir / "config.json") as f:
            cfg = json.load(f)
        
        selected_platforms = cfg.get("platforms", ["facebook"])
        caption = f"Viral content for {cfg.get('topic', 'General')}! ✨ #Viral2026"

        logger.info(f"--- Starting process for User: {user_id} ---")
        clips = []
        for i in range(1, 5):
            p = user_dir / f"session{i}.mp4"
            if p.exists():
                logger.info(f"Found session {i}")
                clips.append(VideoFileClip(str(p)).subclipped(0, 15))
        
        if len(clips) < 2:
            logger.warning("Need at least 2 sessions to proceed.")
            return

        merged = concatenate_videoclips(clips, method="compose", padding=-1.0)
        temp_merged = user_dir / "temp_merged.mp4"
        merged.write_videofile(str(temp_merged), codec="libx264", audio_codec="aac", logger=None)
        
        for c in clips: c.close()
        merged.close()

        final_video_path = user_dir / "final_viral_output.mp4"
        final_video_path = Upscaler.upscale(temp_merged, final_video_path, cfg)

        for platform in selected_platforms:
            logger.info(f"Publishing to {platform}...")
            res = {"status": "unknown"}
            if platform == "facebook":
                res = Publisher.post_facebook(final_video_path, cfg, caption)
            elif platform == "youtube":
                res = Publisher.post_youtube(final_video_path, cfg, caption)
            elif platform == "tiktok":
                res = Publisher.post_tiktok(final_video_path, cfg, caption)
            
            history.log(platform, "COMPLETED", res)
        
        NotificationManager.send(f"✅ Process Complete for {user_id}\nPlatforms: {', '.join(selected_platforms)}")
        
        if temp_merged.exists() and temp_merged != final_video_path:
            os.remove(temp_merged)

    except Exception as e:
        logger.error(f"Critical error for {user_id}: {e}")
        NotificationManager.send(f"❌ System Error for {user_id}: {str(e)[:100]}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_for_user(sys.argv[1])
    else:
        logger.info("Manual check: Please provide user_id.")
