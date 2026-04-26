#!/usr/bin/env python3
"""
FB Viral Automator (Flexible Sessions Version)
Supports 2, 3, or 4 sessions. Defaults to session1 & 2.
"""

import json
import logging
import os
import sys
from pathlib import Path
import requests
from moviepy import VideoFileClip, concatenate_videoclips

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fb-automator")

def load_user_config(user_dir: Path):
    cfg_path = user_dir / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found in {user_dir}")
    with open(cfg_path) as f:
        return json.load(f)

def merge_flexible_sessions(user_dir: Path, cfg: dict):
    # Detect available sessions (session1.mp4 to session4.mp4)
    available_sessions = []
    for i in range(1, 5):
        session_file = user_dir / f"session{i}.mp4"
        if session_file.exists():
            available_sessions.append(session_file)
    
    if len(available_sessions) < 2:
        raise FileNotFoundError(f"At least session1 and session2 must exist in {user_dir}")

    logger.info(f"Found {len(available_sessions)} sessions for {user_dir.name}. Merging...")
    
    clips = []
    # Each session is roughly 15s
    # 2 sessions = 30s, 3 sessions = 45s, 4 sessions = 60s
    for sess_path in available_sessions:
        clip = VideoFileClip(str(sess_path))
        duration = min(clip.duration, 15.0)
        clips.append(clip.subclipped(0, duration))

    # Merge with 1s crossfade between each
    merged = concatenate_videoclips(clips, method="compose", padding=-1.0)
    
    output = user_dir / cfg.get("output_filename", "merged_output.mp4")
    logger.info(f"Writing output: {output.name} (Duration: {merged.duration:.2f}s)")
    
    merged.write_videofile(str(output), codec="libx264", audio_codec="aac", logger=None)
    
    for c in clips: c.close()
    merged.close()
    
    return output

def upload_to_facebook(video_path: Path, cfg: dict):
    token = cfg.get("page_access_token")
    page_id = cfg.get("page_id")
    
    if not token or "your_page" in token:
        logger.warning("No valid FB token found. Skipping upload.")
        return {"status": "skipped", "message": "No token"}

    url = f"https://graph-video.facebook.com/v22.0/{page_id}/videos"
    with open(video_path, "rb") as f:
        files = {"source": f}
        data = {
            "access_token": token, 
            "title": cfg.get("video_title", "Viral Content"),
            "description": cfg.get("video_description", "")
        }
        resp = requests.post(url, data=data, files=files)
    
    return resp.json()

def run_for_user(user_id: str):
    user_dir = Path(__file__).resolve().parent / "users" / user_id
    try:
        cfg = load_user_config(user_dir)
        merged_path = merge_flexible_sessions(user_dir, cfg)
        result = upload_to_facebook(merged_path, cfg)
        logger.info(f"Successfully processed {user_id}: {result}")
    except Exception as e:
        logger.error(f"Error for {user_id}: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_for_user(sys.argv[1])
    else:
        logger.error("Usage: python automator.py <user_id>")
