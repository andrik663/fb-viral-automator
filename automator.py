#!/usr/bin/env python3
"""
FB Viral Automator - OMNI-CHANNEL (Ayrshare Simplified Version)
One API Key to rule them all: Facebook, YouTube, TikTok, and more.

Also provides legacy single-file API (load_config, validate_video,
merge_videos, upload_to_facebook, main) for backward compatibility.
"""

import json
import logging
import os
import sys
import shutil
import time
from datetime import datetime
from pathlib import Path

import requests
from moviepy import VideoFileClip, concatenate_videoclips
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("msaku.ai-ayrshare")

BASE_DIR = Path(__file__).resolve().parent


# ── Notification ────────────────────────────────────────────────

class NotificationManager:
    @staticmethod
    def send(message: str) -> None:
        bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if bot_token and chat_id:
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            try:
                requests.post(
                    url,
                    json={"chat_id": chat_id, "text": message},
                    timeout=10,
                )
            except requests.RequestException as exc:
                logger.warning("Telegram notification failed: %s", exc)


# ── History ─────────────────────────────────────────────────────

class HistoryManager:
    def __init__(self, user_dir: Path):
        self.history_file = user_dir / "history.json"
        if not self.history_file.exists():
            with open(self.history_file, "w") as f:
                json.dump([], f)

    def log(self, status, details):
        with open(self.history_file, "r+") as f:
            data = json.load(f)
            data.append({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": status,
                "details": details,
            })
            f.seek(0)
            json.dump(data, f, indent=2)
            f.truncate()


# ── Ayrshare Publisher ──────────────────────────────────────────

class Publisher:
    """Unified publishing using Ayrshare API."""

    @staticmethod
    def post_omni(path, cfg, caption):
        api_key = os.getenv("AYRSHARE_API_KEY")
        if not api_key:
            logger.error("No AYRSHARE_API_KEY found in .env!")
            return {"status": "error", "message": "Missing Ayrshare API Key"}

        platforms = cfg.get("platforms", ["facebook", "youtube", "tiktok"])
        logger.info("Publishing to %s via Ayrshare...", platforms)

        url = "https://app.ayrshare.com/api/post"
        headers = {"Authorization": f"Bearer {api_key}"}

        try:
            with open(path, "rb") as video:
                files = {"media[]": video}
                data = {
                    "post": caption,
                    "platforms": platforms,
                    "title": cfg.get("video_title", "Viral Content"),
                }
                resp = requests.post(
                    url, headers=headers, files=files, data=data, timeout=600,
                )
                return resp.json()
        except requests.RequestException as exc:
            logger.error("Ayrshare error: %s", exc)
            return {"status": "error", "message": str(exc)}


# ── Omni-channel per-user flow ──────────────────────────────────

def run_for_user(user_id: str) -> None:
    user_dir = BASE_DIR / "users" / user_id
    history = HistoryManager(user_dir)

    clips = []
    try:
        with open(user_dir / "config.json") as f:
            cfg = json.load(f)

        caption = (
            f"Check this out! #Viral2026 #{cfg.get('topic', 'Content')}"
        )

        for i in range(1, 5):
            p = user_dir / f"session{i}.mp4"
            if p.exists():
                clip = VideoFileClip(str(p))
                clips.append(clip.subclipped(0, min(15, clip.duration)))

        if len(clips) < 2:
            logger.warning("Waiting for sessions in %s...", user_id)
            return

        final_clip = concatenate_videoclips(clips, method="compose", padding=-1.0)
        output_path = user_dir / "final_viral_video.mp4"
        final_clip.write_videofile(
            str(output_path), codec="libx264", audio_codec="aac", logger=None,
        )
        final_clip.close()

        result = Publisher.post_omni(output_path, cfg, caption)

        if result.get("status") == "success" or "refId" in result:
            history.log("SUCCESS", result)
            NotificationManager.send(
                f"OMNI-POST SUCCESS for {user_id}!\n"
                f"Platforms: {cfg.get('platforms')}"
            )
        else:
            history.log("FAILED/DRAFT", result)
            NotificationManager.send(
                f"OMNI-POST FAILED for {user_id}. Moved to History."
            )

    except Exception as exc:
        logger.error("System error: %s", exc)
        NotificationManager.send(
            f"Critical Error for {user_id}: {str(exc)[:100]}"
        )
    finally:
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass


# ══════════════════════════════════════════════════════════════════
# LEGACY SINGLE-FILE API (used by tests and backward-compat callers)
# ══════════════════════════════════════════════════════════════════

_MAX_RETRIES = 3
_RETRY_BACKOFF = 5


def load_config() -> dict:
    """Load configuration from env vars or ``config.json``, exit on failure."""
    cfg = {}

    # Try .env / environment first
    token = os.getenv("PAGE_ACCESS_TOKEN")
    page_id = os.getenv("PAGE_ID")
    if token and page_id:
        cfg["page_access_token"] = token
        cfg["page_id"] = page_id
        cfg["video_title"] = os.getenv("VIDEO_TITLE", "My Viral Video")
        cfg["video_description"] = os.getenv(
            "VIDEO_DESCRIPTION", "Automated upload via FB Viral Automator"
        )
        cfg["merged_duration"] = int(os.getenv("MERGED_DURATION", "30"))
        cfg["crossfade_duration"] = float(os.getenv("CROSSFADE_DURATION", "1.0"))
        cfg["output_filename"] = os.getenv("OUTPUT_FILENAME", "merged_output.mp4")
        return cfg

    # Fall back to config.json
    cfg_path = BASE_DIR / "config.json"
    if cfg_path.exists():
        with open(cfg_path) as f:
            data = json.load(f)
        required = ("page_access_token", "page_id")
        if all(k in data for k in required):
            data.setdefault("video_title", "My Viral Video")
            data.setdefault(
                "video_description", "Automated upload via FB Viral Automator"
            )
            data.setdefault("merged_duration", 30)
            data.setdefault("crossfade_duration", 1.0)
            data.setdefault("output_filename", "merged_output.mp4")
            return data

    logger.error("No valid configuration found. Provide env vars or config.json.")
    sys.exit(1)


def validate_video(path) -> None:
    """Raise if *path* does not point to a usable video file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Video file not found: {p}")
    if p.stat().st_size == 0:
        raise ValueError(f"Video file is empty: {p}")


def merge_videos(
    path1: str,
    path2: str,
    output: str,
    target_duration: int = 30,
    crossfade: float = 1.0,
) -> str:
    """Merge two videos with optional crossfade, trim to *target_duration*."""
    validate_video(path1)
    validate_video(path2)

    clip1 = VideoFileClip(path1)
    clip2 = VideoFileClip(path2)

    try:
        # Normalise resolution to the larger of the two
        target_w = max(clip1.w, clip2.w)
        target_h = max(clip1.h, clip2.h)

        def _resize(clip, tw, th):
            if clip.w != tw or clip.h != th:
                return clip.resized((tw, th))
            return clip

        clip1 = _resize(clip1, target_w, target_h)
        clip2 = _resize(clip2, target_w, target_h)

        # Trim clips so combined length hits target
        effective_crossfade = max(0.0, crossfade)
        available = target_duration + effective_crossfade
        half = available / 2
        clip1 = clip1.subclipped(0, min(half, clip1.duration))
        clip2 = clip2.subclipped(0, min(half, clip2.duration))

        if effective_crossfade > 0 and effective_crossfade < min(clip1.duration, clip2.duration):
            final = concatenate_videoclips(
                [clip1, clip2],
                method="compose",
                padding=-effective_crossfade,
            )
        else:
            final = concatenate_videoclips([clip1, clip2], method="compose")

        final.write_videofile(output, codec="libx264", audio_codec="aac", logger=None)
        final.close()
    finally:
        clip1.close()
        clip2.close()

    return output


def upload_to_facebook(
    video_path: str,
    page_id: str = "",
    access_token: str = "",
    title: str = "",
    description: str = "",
) -> dict:
    """Upload a video to Facebook with retry on transient/rate-limit errors."""
    validate_video(video_path)

    url = f"https://graph-video.facebook.com/v18.0/{page_id}/videos"

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            with open(video_path, "rb") as vf:
                resp = requests.post(
                    url,
                    files={"source": vf},
                    data={
                        "access_token": access_token,
                        "title": title,
                        "description": description,
                    },
                    timeout=300,
                )

            if resp.status_code == 200:
                return resp.json()

            error_data = resp.json().get("error", {})
            code = error_data.get("code", 0)

            # Rate limit / transient → retry
            if code in (4, 32, 17):
                logger.warning(
                    "Rate limited (code %s), retry %s/%s",
                    code, attempt, _MAX_RETRIES,
                )
                time.sleep(_RETRY_BACKOFF * attempt)
                continue

            raise RuntimeError(
                f"Facebook API error (code {code}): {error_data.get('message', resp.text)}"
            )

        except (requests.ConnectionError, requests.Timeout) as exc:
            logger.warning(
                "Network error: %s, retry %s/%s", exc, attempt, _MAX_RETRIES,
            )
            if attempt == _MAX_RETRIES:
                raise RuntimeError(
                    f"Upload failed after {_MAX_RETRIES} retries: {exc}"
                )
            time.sleep(_RETRY_BACKOFF * attempt)

    raise RuntimeError(f"Upload failed after {_MAX_RETRIES} retries")


def main() -> None:
    """Legacy single-file entry point: merge + optional upload."""
    cfg = load_config()

    src1 = BASE_DIR / "session1.mp4"
    src2 = BASE_DIR / "session2.mp4"
    out = BASE_DIR / cfg.get("output_filename", "merged_output.mp4")

    validate_video(src1)
    validate_video(src2)

    merge_videos(
        str(src1),
        str(src2),
        str(out),
        target_duration=cfg.get("merged_duration", 30),
        crossfade=cfg.get("crossfade_duration", 1.0),
    )
    logger.info("Merged video saved to %s", out)

    token = cfg.get("page_access_token", "")
    if not token or "your_" in token:
        logger.info("No valid access token — skipping upload.")
        sys.exit(0)

    result = upload_to_facebook(
        str(out),
        page_id=cfg["page_id"],
        access_token=token,
        title=cfg.get("video_title", ""),
        description=cfg.get("video_description", ""),
    )
    logger.info("Uploaded: %s", result)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_for_user(sys.argv[1])
    else:
        main()
