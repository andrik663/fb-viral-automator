#!/usr/bin/env python3
"""
FB Viral Automator (AI Content Version)
Supports 2-4 sessions and AI-generated viral captions.
"""

import json
import logging
import os
import sys
import random
from pathlib import Path
import requests
from moviepy import VideoFileClip, concatenate_videoclips

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fb-automator")

def generate_ai_caption(theme: str, user_id: str):
    """
    Simulates AI Writing to create unique viral captions.
    In production, this would call OpenAI or Anthropic API.
    """
    templates = [
        "Kalian nggak bakal percaya apa yang ada di balik {theme} ini! 😱✨ #Viral #Future",
        "Evolusi {theme} yang bikin mata nggak bisa kedip. Masa depan sudah di depan mata! 🚀🔥",
        "Pernah bayangin {theme} jadi kayak gini? Teknologi emang gila banget! 🤖💎",
        "POV: Kamu menemukan rahasia terbesar di dalam {theme}. Siap-siap kaget! 📺🌟",
        "Jangan skip! Ini adalah penampakan {theme} paling estetik tahun 2026. 😍📈"
    ]
    caption = random.choice(templates).format(theme=theme)
    # Add unique ID to satisfy algorithm variety
    return f"{caption}\n\n[ID: {user_id}-{random.randint(1000, 9999)}]"

def load_user_config(user_dir: Path):
    cfg_path = user_dir / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found in {user_dir}")
    with open(cfg_path) as f:
        return json.load(f)

def merge_flexible_sessions(user_dir: Path, cfg: dict):
    available_sessions = []
    for i in range(1, 5):
        session_file = user_dir / f"session{i}.mp4"
        if session_file.exists():
            available_sessions.append(session_file)
    
    if len(available_sessions) < 2:
        raise FileNotFoundError(f"At least session1 and session2 must exist in {user_dir}")

    logger.info(f"Merging {len(available_sessions)} sessions for {user_dir.name}...")
    
    clips = []
    for sess_path in available_sessions:
        clip = VideoFileClip(str(sess_path))
        duration = min(clip.duration, 15.0)
        clips.append(clip.subclipped(0, duration))

    merged = concatenate_videoclips(clips, method="compose", padding=-1.0)
    output = user_dir / cfg.get("output_filename", "merged_output.mp4")
    merged.write_videofile(str(output), codec="libx264", audio_codec="aac", logger=None)
    
    for c in clips: c.close()
    merged.close()
    return output

def upload_to_facebook(video_path: Path, cfg: dict, caption: str):
    token = cfg.get("page_access_token")
    page_id = cfg.get("page_id")
    
    if not token or "your_page" in token:
        logger.warning("No valid FB token. Skipping upload.")
        return {"status": "skipped"}

    url = f"https://graph-video.facebook.com/v22.0/{page_id}/videos"
    with open(video_path, "rb") as f:
        files = {"source": f}
        data = {
            "access_token": token, 
            "title": cfg.get("video_title", "Viral Content"),
            "description": caption 
        }
        resp = requests.post(url, data=data, files=files)
    
    return resp.json()

def run_for_user(user_id: str):
    user_dir = Path(__file__).resolve().parent / "users" / user_id
    try:
        cfg = load_user_config(user_dir)
        
        merged_path = merge_flexible_sessions(user_dir, cfg)
        
        theme = cfg.get("video_theme", "Teknologi Masa Depan")
        ai_caption = generate_ai_caption(theme, user_id)
        logger.info(f"Generated AI Caption: {ai_caption}")
        
        result = upload_to_facebook(merged_path, cfg, ai_caption)
        logger.info(f"Successfully processed {user_id}: {result}")
    except Exception as e:
        logger.error(f"Error for {user_id}: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_for_user(sys.argv[1])
    else:
        logger.error("Usage: python automator.py <user_id>")
