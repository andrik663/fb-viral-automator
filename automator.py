#!/usr/bin/env python3
"""
FB Viral Automator — merge two video sessions into a 30-second clip
and upload to a Facebook Page via the Graph API.
"""

import json
import logging
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from moviepy import (
    VideoFileClip,
    concatenate_videoclips,
    CompositeVideoClip,
    vfx,
)

# ── Logging ──────────────────────────────────────────────────

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("fb-viral-automator")

# ── Configuration ──────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent

def load_config() → dict:
    """Load configuration from .env first, fall back to config.json."""
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    # Try env vars first (from .env or system)
    token = os.getenv("PAGE_ACCESS_TOKEN", "").strip()
    page_id = os.getenv("PAGE_ID", "").strip()

    if token and page_id:
        return {
            "page_access_token": token,
            "page_id": page_id,
            "video_title": os.getenv("VIDEO_TITLE", "My Merged Video"),
            "video_description": os.getenv("VIDEO_DESCRIPTION", "Automated upload via FB Viral Automator"),
            "merged_duration": float(os.getenv("MERGED_DURATION", "30")),
            "crossfade_duration": float(os.getenv("CROSSFADE_DURATION", "1.0")),
            "output_filename": os.getenv("OUTPUT_FILENAME", "merged_output.mp4"),
        }

    # Fall back to config.json
    cfg_path = BASE_DIR / "config.json"
    if cfg_path.exists():
        with open(cfg_path) as f:
            cfg = json.load(f)
        logger.info("Loaded configuration from config.json")
        return cfg

    logger.error("No .env or config.json found. Copy .env.template to .env and fill in your credentials.")
    sys.exit(1)

# ── Video Merging ──────────────────────────

def validate_video(path: Path) → None:
    """Ensure the video file exists and is readable."""
    if not path.exists():
        raise FileNotFoundError(f"Video file not found: {path}")
    if path.stat().st_size == 0:
        raise ValueError(f"Video file is empty: {path}")


def merge_videos(
    video1_path: str,
    video2_path: str,
    output_path: str,
    target_duration: float = 30.0,
    crossfade: float = 1.0,
) → str:
    """
    Merge two video files into a single clip of *target_duration* seconds.

    Strategy:
    1. Load both clips.
    2. Normalise resolution to the larger of the two (pad/resize the smaller).
    3. Trim each clip so their combined length (minus crossfade overlap) equals
       *target_duration*.
    4. Apply a crossfade transition between them.
    5. Write the result to *output_path*.
    """
    p1, p2 = Path(video1_path), Path(video2_path)
    validate_video(p1)
    validate_video(p2)

    logger.info("Loading video files …")
    clip1 = VideoFileClip(str(p1))
    clip2 = VideoFileClip(str(p2))

    logger.info(
        "  session1: %.2fs @ %dx%d | session2: %.2fs @ %dx%d",
        clip1.duration, clip1.w, clip1.h,
        clip2.duration, clip2.w, clip2.h,
    )

    # Normalise resolution — resize the smaller clip to match the larger one
    target_w = max(clip1.w, clip2.w)
    target_h = max(clip1.h, clip2.h)
    if (clip1.w, clip1.h) != (target_w, target_h):
        clip1 = clip1.resized((target_w, target_h))
    if (clip2.w, clip2.h) != (target_w, target_h):
        clip2 = clip2.resized((target_w, target_h))

    # Normalise FPS
    target_fps = max(clip1.fps or 24, clip2.fps or 24)

    # Calculate per-clip durations so total = target_duration
    # With crossfade overlap the formula is: d1 + d2 - crossfade = target
    effective = target_duration + crossfade
    half = effective / 2.0
    d1 = min(clip1.duration, half)
    d2 = min(clip2.duration, effective - d1)

    # If clips are too short, take whatever is available
    if d1 + d2 - crossfade < target_duration:
        crossfade = max(0, d1 + d2 - target_duration)
        logger.warning(
            "Source clips are shorter than %.0fs — output will be %.2fs",
            target_duration, d1 + d2 - crossfade,
        )

    clip1 = clip1.subclipped(0, d1)
    clip2 = clip2.subclipped(0, d2)

    logger.info("Merging clips with %.1fs crossfade …", crossfade)

    if crossfade > 0:
        merged = concatenate_videoclips(
            [clip1, clip2],
            method="compose",
            padding=-crossfade,
        )
    else:
        merged = concatenate_videoclips([clip1, clip2], method="compose")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Writing merged video to %s (%.2fs) …", out, merged.duration)
    merged.write_videofile(
        str(out),
        fps=target_fps,
        codec="libx264",
        audio_codec="aac",
        logger=None,  # suppress moviepy's own progress bar
    )

    # Cleanup
    clip1.close()
    clip2.close()
    merged.close()

    size_mb = out.stat().st_size / (1024 * 1024)
    logger.info("✅  Merge complete — %s (%.1f MB)", out.name, size_mb)
    return str(out)

# ── Facebook Upload ──────────────────────────

GRAPH_API_BASE = "https://graph-video.facebook.com/v22.0"
MAX_RETRIES = 3
RETRY_BACKOFF = 5  # seconds


def upload_to_facebook(
    video_path: str,
    page_id: str,
    access_token: str,
    title: str = "",
    description: str = "",
) → dict:
    """
    Upload a video to a Facebook Page using the Graph API resumable upload.

    Returns the API JSON response on success.
    Raises RuntimeError on persistent failure.
    """
    fpath = Path(video_path)
    if not fpath.exists():
        raise FileNotFoundError(f"Merged video not found: {fpath}")

    url = f"{GRAPH_API_BASE}/{page_id}/videos"
    file_size = fpath.stat().st_size
    logger.info("Uploading %s (%.1f MB) to page %s …", fpath.name, file_size / 1e6, page_id)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with open(fpath, "rb") as vf:
                files = {"source": (fpath.name, vf, "video/mp4")}
                data = {
                    "access_token": access_token,
                    "title": title,
                    "description": description,
                }
                resp = requests.post(url, data=data, files=files, timeout=300)

            if resp.status_code == 200:
                result = resp.json()
                video_id = result.get("id", "unknown")
                logger.info("✅  Upload successful — video ID: %s", video_id)
                return result

            # Handle rate limiting (error code 32 / 4)
            error_data = resp.json().get("error", {})
            error_code = error_data.get("code", 0)
            error_msg = error_data.get("message", resp.text[:200])

            if error_code in (4, 32, 17):
                wait = RETRY_BACKOFF * attempt * 2
                logger.warning(
                    "Rate limited (code %d) — retrying in %ds (attempt %d/%d): %s",
                    error_code, wait, attempt, MAX_RETRIES, error_msg,
                )
                time.sleep(wait)
                continue

            # Non-retriable API error
            raise RuntimeError(
                f"Facebook API error {resp.status_code} (code {error_code}): {error_msg}"
            )

        except requests.exceptions.ConnectionError as exc:
            wait = RETRY_BACKOFF * attempt
            logger.warning(
                "Connection error — retrying in %ds (attempt %d/%d): %s",
                wait, attempt, MAX_RETRIES, exc,
            )
            time.sleep(wait)
        except requests.exceptions.Timeout:
            wait = RETRY_BACKOFF * attempt
            logger.warning(
                "Upload timed out — retrying in %ds (attempt %d/%d)",
                wait, attempt, MAX_RETRIES,
            )
            time.sleep(wait)

    raise RuntimeError(f"Upload failed after {MAX_RETRIES} attempts")

# ── Main ─────────────────────────────────────────────

def main() → None:
    logger.info("═══ FB Viral Automator ═══")

    cfg = load_config()

    session1 = str(BASE_DIR / "session1.mp4")
    session2 = str(BASE_DIR / "session2.mp4")
    output = str(BASE_DIR / cfg.get("output_filename", "merged_output.mp4"))

    # ── Step 1: Merge ────────────────────────────────────
    try:
        merged_path = merge_videos(
            session1,
            session2,
            output,
            target_duration=float(cfg.get("merged_duration", 30)),
            crossfade=float(cfg.get("crossfade_duration", 1.0)),
        )
    except FileNotFoundError as exc:
        logger.error("❌  %s", exc)
        sys.exit(1)
    except Exception as exc:
        logger.error("❌  Merge failed: %s", exc, exc_info=True)
        sys.exit(1)

    # ── Step 2: Upload ───────────────────────────────────
    token = cfg["page_access_token"]
    page_id = cfg["page_id"]

    if token in ("", "your_page_access_token_here"):
        logger.warning("⚠️  No real PAGE_ACCESS_TOKEN set — skipping upload. "
                       "Edit .env or config.json to enable uploading.")
        sys.exit(0)

    try:
        result = upload_to_facebook(
            merged_path,
            page_id,
            token,
            title=cfg.get("video_title", ""),
            description=cfg.get("video_description", ""),
        )
        logger.info("Upload response: %s", json.dumps(result, indent=2))
    except RuntimeError as exc:
        logger.error("❌  Upload failed: %s", exc)
        sys.exit(1)
    except Exception as exc:
        logger.error("❌  Unexpected upload error: %s", exc, exc_info=True)
        sys.exit(1)

    logger.info("═══ Done ═══")


if __name__ == "__main__":
    main()
