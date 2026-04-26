#!/usr/bin/env python3
"""
FB Viral Automator (AI Strategy Version)
1. Topic Selection
2. AI Viral Ideation (Prompt Generation for Session 1-4)
3. Content Merging & AI Captioning
4. Automated Upload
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
logger = logging.getLogger("msaku.ai-automator")

EMERGENT_API_URL = "https://integrations.emergentagent.com/llm/v1/chat/completions"
API_KEY = "sk-emergent-b660d690eEa2dEd3dA"

class ViralBrain:
    @staticmethod
    def generate_viral_strategy(topic, sub_topic, num_sessions=2):
        """Generates original video prompts that don't exist yet on FB."""
        prompt = (
            f"Role: Viral Content Strategist for Facebook. "
            f"Topic: {topic}, Sub-Topic: {sub_topic}. "
            f"Task: Generate {num_sessions} unique video prompts for a social media video. "
            f"Each prompt must be 15 seconds, cinematic, high-energy, and 'never seen before' on FB. "
            f"Return JSON format: {{'session1': 'prompt...', 'session2': 'prompt...', 'caption': 'viral caption'}}"
        )
        
        headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": "gpt-4o",
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"}
        }
        
        try:
            resp = requests.post(EMERGENT_API_URL, headers=headers, json=payload, timeout=30)
            data = resp.json()
            return json.loads(data['choices'][0]['message']['content'])
        except Exception as e:
            logger.error(f"AI Brain Error: {e}")
            return {
                "session1": f"Cinematic POV of {sub_topic} futuristic world.",
                "session2": f"Unexpected twist ending involving {topic}.",
                "caption": f"Gak nyangka banget {topic} bisa jadi kayak gini! 🔥"
            }

def load_user_config(user_dir: Path):
    cfg_path = user_dir / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found in {user_dir}")
    with open(cfg_path) as f:
        return json.load(f)

def merge_videos(user_dir: Path, cfg: dict):
    available_sessions = []
    for i in range(1, 5):
        session_file = user_dir / f"session{i}.mp4"
        if session_file.exists():
            available_sessions.append(session_file)
    
    if len(available_sessions) < 2:
        logger.warning(f"Waiting for at least 2 sessions to exist in {user_dir}...")
        return None

    clips = [VideoFileClip(str(p)).subclipped(0, 15) for p in available_sessions]
    merged = concatenate_videoclips(clips, method="compose", padding=-1.0)
    
    output = user_dir / cfg.get("output_filename", "merged_output.mp4")
    merged.write_videofile(str(output), codec="libx264", audio_codec="aac", logger=None)
    
    for c in clips: c.close()
    merged.close()
    return output

def upload_to_facebook(video_path: Path, cfg: dict, caption: str):
    token = cfg.get("page_access_token")
    page_id = cfg.get("page_id")
    if not token or "your_page" in token: return {"status": "skipped"}

    url = f"https://graph-video.facebook.com/v22.0/{page_id}/videos"
    with open(video_path, "rb") as f:
        files = {"source": f}
        data = {"access_token": token, "description": caption}
        resp = requests.post(url, data=data, files=files)
    return resp.json()

def run_for_user(user_id: str):
    user_dir = Path(__file__).resolve().parent / "users" / user_id
    try:
        cfg = load_user_config(user_dir)
        topic = cfg.get("topic", "Hiburan")
        sub_topic = cfg.get("sub_topic", "Teknologi Futuristik")
        
        logger.info(f"AI Brain is ideating for {user_id}...")
        strategy = ViralBrain.generate_viral_strategy(topic, sub_topic)
        
        with open(user_dir / "ai_strategy.json", "w") as f:
            json.dump(strategy, f, indent=2)
        
        logger.info(f"AI Generated Prompts:\nSession 1: {strategy.get('session1')}\nSession 2: {strategy.get('session2')}")
        
        merged_path = merge_videos(user_dir, cfg)
        if not merged_path:
            logger.info("Video files not found yet. Strategy saved. Please upload videos based on ai_strategy.json.")
            return

        result = upload_to_facebook(merged_path, cfg, strategy.get('caption'))
        logger.info(f"Successfully processed {user_id}: {result}")
        
    except Exception as e:
        logger.error(f"Error for {user_id}: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_for_user(sys.argv[1])
    else:
        logger.error("Usage: python automator.py <user_id>")
