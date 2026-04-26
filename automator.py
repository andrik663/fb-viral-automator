#!/usr/bin/env python3
"""
FB Viral Automator (Multi-User Version)
"""

import json
import logging
import os
import sys
import time
from pathlib import Path
import requests
from moviepy import VideoFileClip, concatenate_videoclips

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fb-automator")

def load_user_config(user_dir: Path):
    cfg_path = user_dir / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found for user in {user_dir}")
    with open(cfg_path) as f:
        return json.load(f)

def merge_videos(user_dir: Path, cfg: dict):
    s1 = user_dir / "session1.mp4"
    s2 = user_dir / "session2.mp4"
    output = user_dir / cfg.get("output_filename", "merged_output.mp4")

    if not s1.exists() or not s2.exists():
        raise FileNotFoundError(f"Missing session videos in {user_dir}")

    logger.info(f"Merging videos for user in {user_dir.name}...")
    clip1 = VideoFileClip(str(s1)).subclipped(0, 15) 
    clip2 = VideoFileClip(str(s2)).subclipped(0, 15)
    
    merged = concatenate_videoclips([clip1, clip2], method="compose")
    merged.write_videofile(str(output), codec="libx264", audio_codec="aac", logger=None)
    
    clip1.close()
    clip2.close()
    merged.close()
    return output

def upload_to_facebook(video_path: Path, cfg: dict):
    token = cfg.get("page_access_token")
    page_id = cfg.get("page_id")
    
    if not token or "here" in token:
        logger.warning("No valid token. Skipping upload.")
        return None

    url = f"https://graph-video.facebook.com/v22.0/{page_id}/videos"
    with open(video_path, "rb") as f:
        files = {"source": f}
        data = {"access_token": token, "description": cfg.get("video_description", "")}
        resp = requests.post(url, data=data, files=files)
    
    return resp.json()

def run_for_user(user_id: str):
    user_dir = Path(__file__).resolve().parent / "users" / user_id
    try:
        cfg = load_user_config(user_dir)
        merged_path = merge_videos(user_dir, cfg)
        result = upload_to_facebook(merged_path, cfg)
        logger.info(f"Done for {user_id}: {result}")
    except Exception as e:
        logger.error(f"Error for {user_id}: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_for_user(sys.argv[1])
    else:
        logger.error("Please provide a user_id")
