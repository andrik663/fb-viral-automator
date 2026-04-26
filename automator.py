#!/usr/bin/env python3
"""
FB Viral Automator - OMNI-CHANNEL (Ayrshare Simplified Version)
One API Key to rule them all: Facebook, YouTube, TikTok, and more.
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
from moviepy import VideoFileClip, concatenate_videoclips, AudioFileClip
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("msaku.ai-ayrshare")

class NotificationManager:
    @staticmethod
    def send(message):
        bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if bot_token and chat_id:
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            try: requests.post(url, json={"chat_id": chat_id, "text": message}, timeout=10)
            except: pass

class HistoryManager:
    def __init__(self, user_dir: Path):
        self.history_file = user_dir / "history.json"
        if not self.history_file.exists():
            with open(self.history_file, "w") as f: json.dump([], f)

    def log(self, status, details):
        with open(self.history_file, "r+") as f:
            data = json.load(f)
            data.append({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": status,
                "details": details
            })
            f.seek(0)
            json.dump(data, f, indent=2)

class Publisher:
    """Unified Publishing using Ayrshare API."""
    @staticmethod
    def post_omni(path, cfg, caption):
        api_key = os.getenv("AYRSHARE_API_KEY")
        if not api_key:
            logger.error("No AYRSHARE_API_KEY found in .env!")
            return {"status": "error", "message": "Missing Ayrshare API Key"}

        platforms = cfg.get("platforms", ["facebook", "youtube", "tiktok"])
        logger.info(f"Publishing to {platforms} via Ayrshare...")
        
        url = "https://app.ayrshare.com/api/post"
        headers = {'Authorization': f'Bearer {api_key}'}
        
        try:
            with open(path, 'rb') as video:
                files = {'media[]': video}
                data = {
                    'post': caption,
                    'platforms': platforms,
                    'title': cfg.get("video_title", "Viral Content")
                }
                resp = requests.post(url, headers=headers, files=files, data=data, timeout=600)
                return resp.json()
        except Exception as e:
            logger.error(f"Ayrshare error: {e}")
            return {"status": "error", "message": str(e)}

def run_for_user(user_id):
    base_path = Path(__file__).resolve().parent
    user_dir = base_path / "users" / user_id
    history = HistoryManager(user_dir)
    
    try:
        with open(user_dir / "config.json") as f:
            cfg = json.load(f)
        
        caption = f"Check this out! 🚀 #Viral2026 #{cfg.get('topic', 'Content')}"

        clips = []
        for i in range(1, 5):
            p = user_dir / f"session{i}.mp4"
            if p.exists():
                clips.append(VideoFileClip(str(p)).subclipped(0, 15))
        
        if len(clips) < 2:
            logger.warning(f"Waiting for sessions in {user_id}...")
            return

        final_clip = concatenate_videoclips(clips, method="compose", padding=-1.0)
        output_path = user_dir / "final_viral_video.mp4"
        final_clip.write_videofile(str(output_path), codec="libx264", audio_codec="aac", logger=None)

        result = Publisher.post_omni(output_path, cfg, caption)
        
        if result.get("status") == "success" or "refId" in result:
            history.log("SUCCESS", result)
            NotificationManager.send(f"✅ OMNI-POST SUCCESS for {user_id}!\nPlatforms: {cfg.get('platforms')}")
        else:
            history.log("FAILED/DRAFT", result)
            NotificationManager.send(f"⚠️ OMNI-POST FAILED for {user_id}. Moved to History.")

    except Exception as e:
        logger.error(f"System error: {e}")
        NotificationManager.send(f"❌ Critical Error for {user_id}: {str(e)[:100]}")

if __name__ == "__main__":
    if len(sys.argv) > 1: run_for_user(sys.argv[1])
