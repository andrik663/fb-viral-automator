"""Tests for FB Viral Automator."""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure project root is on the path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import automator


# ── Fixtures ───────────────────────────────────────────────────

@pytest.fixture
def tmp_dir(tmp_path):
    return tmp_path


def _make_color_clip(path, size, color, duration):
    from moviepy import ColorClip
    clip = ColorClip(size=size, color=color, duration=duration).with_fps(24)
    clip.write_videofile(str(path), codec="libx264", audio=False, logger=None)
    clip.close()


@pytest.fixture
def sample_videos(tmp_dir):
    """Two tiny 5-second MP4 files."""
    paths = []
    for name in ("session1.mp4", "session2.mp4"):
        p = tmp_dir / name
        _make_color_clip(p, (320, 240), (255, 0, 0), 5)
        paths.append(str(p))
    return paths


@pytest.fixture
def long_videos(tmp_dir):
    """Two 20-second videos to test the 30s target trim."""
    paths = []
    for name, color in [("long1.mp4", (0, 255, 0)), ("long2.mp4", (0, 0, 255))]:
        p = tmp_dir / name
        _make_color_clip(p, (640, 480), color, 20)
        paths.append(str(p))
    return paths


# ── Config tests ─────────────────────────────────────────────

class TestLoadConfig:
    def test_loads_from_env(self, monkeypatch, tmp_dir):
        monkeypatch.setenv("PAGE_ACCESS_TOKEN", "tok123")
        monkeypatch.setenv("PAGE_ID", "pg456")
        monkeypatch.setenv("VIDEO_TITLE", "Test Title")
        monkeypatch.setattr(automator, "BASE_DIR", tmp_dir)
        cfg = automator.load_config()
        assert cfg["page_access_token"] == "tok123"
        assert cfg["page_id"] == "pg456"
        assert cfg["video_title"] == "Test Title"

    def test_loads_from_config_json(self, monkeypatch, tmp_dir):
        monkeypatch.delenv("PAGE_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("PAGE_ID", raising=False)
        monkeypatch.setattr(automator, "BASE_DIR", tmp_dir)
        cfg_data = {"page_access_token": "json_tok", "page_id": "json_pg", "video_title": "JSON Title"}
        (tmp_dir / "config.json").write_text(json.dumps(cfg_data))
        cfg = automator.load_config()
        assert cfg["page_access_token"] == "json_tok"

    def test_exits_with_no_config(self, monkeypatch, tmp_dir):
        monkeypatch.delenv("PAGE_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("PAGE_ID", raising=False)
        monkeypatch.setattr(automator, "BASE_DIR", tmp_dir)
        with pytest.raises(SystemExit):
            automator.load_config()


# ── Validation tests ──────────────────────────────────────

class TestValidateVideo:
    def test_missing_file(self, tmp_dir):
        with pytest.raises(FileNotFoundError):
            automator.validate_video(tmp_dir / "nope.mp4")

    def test_empty_file(self, tmp_dir):
        p = tmp_dir / "empty.mp4"
        p.write_bytes(b"")
        with pytest.raises(ValueError, match="empty"):
            automator.validate_video(p)

    def test_valid_file(self, tmp_dir):
        p = tmp_dir / "good.mp4"
        p.write_bytes(b"\x00" * 100)
        automator.validate_video(p)


# ── Merge tests ──────────────────────────────────────────────

class TestMergeVideos:
    def test_merge_produces_output(self, sample_videos, tmp_dir):
        out = str(tmp_dir / "merged.mp4")
        result = automator.merge_videos(
            sample_videos[0], sample_videos[1], out,
            target_duration=8, crossfade=0.5,
        )
        assert Path(result).exists()
        assert Path(result).stat().st_size > 0

    def test_merge_respects_target_duration(self, long_videos, tmp_dir):
        from moviepy import VideoFileClip
        out = str(tmp_dir / "merged30.mp4")
        automator.merge_videos(long_videos[0], long_videos[1], out, target_duration=30, crossfade=1.0)
        clip = VideoFileClip(out)
        assert abs(clip.duration - 30.0) < 0.5, f"Duration was {clip.duration}"
        clip.close()

    def test_merge_missing_file_raises(self, tmp_dir):
        with pytest.raises(FileNotFoundError):
            automator.merge_videos(str(tmp_dir / "no1.mp4"), str(tmp_dir / "no2.mp4"), str(tmp_dir / "out.mp4"))

    def test_merge_different_resolutions(self, tmp_dir):
        p1 = tmp_dir / "small.mp4"
        p2 = tmp_dir / "big.mp4"
        _make_color_clip(p1, (320, 240), (255, 0, 0), 3)
        _make_color_clip(p2, (640, 480), (0, 0, 255), 3)

        out = str(tmp_dir / "merged_res.mp4")
        automator.merge_videos(str(p1), str(p2), out, target_duration=5, crossfade=0.5)

        from moviepy import VideoFileClip
        merged = VideoFileClip(out)
        assert merged.w == 640
        assert merged.h == 480
        merged.close()

    def test_zero_crossfade(self, sample_videos, tmp_dir):
        out = str(tmp_dir / "hard_cut.mp4")
        result = automator.merge_videos(
            sample_videos[0], sample_videos[1], out,
            target_duration=8, crossfade=0.0,
        )
        assert Path(result).exists()


# ── Upload tests ──────────────────────────────────────────────

class TestUploadToFacebook:
    def test_successful_upload(self, sample_videos):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"id": "12345"}
        with patch("automator.requests.post", return_value=mock_resp):
            result = automator.upload_to_facebook(sample_videos[0], "pgid", "tok", "title", "desc")
        assert result["id"] == "12345"

    def test_rate_limit_retry(self, sample_videos):
        rate_resp = MagicMock()
        rate_resp.status_code = 400
        rate_resp.json.return_value = {"error": {"code": 4, "message": "limit"}}

        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {"id": "999"}

        with patch("automator.requests.post", side_effect=[rate_resp, ok_resp]):
            with patch("automator.time.sleep"):
                result = automator.upload_to_facebook(sample_videos[0], "pg", "tok")
        assert result["id"] == "999"

    def test_non_retriable_error(self, sample_videos):
        err_resp = MagicMock()
        err_resp.status_code = 400
        err_resp.json.return_value = {"error": {"code": 190, "message": "bad token"}}
        err_resp.text = "bad token"
        with patch("automator.requests.post", return_value=err_resp):
            with pytest.raises(RuntimeError, match="190"):
                automator.upload_to_facebook(sample_videos[0], "pg", "tok")

    def test_missing_video_raises(self, tmp_dir):
        with pytest.raises(FileNotFoundError):
            automator.upload_to_facebook(str(tmp_dir / "nope.mp4"), "pg", "tok")

    def test_connection_error_retry_exhausted(self, sample_videos):
        import requests as req_lib
        with patch("automator.requests.post", side_effect=req_lib.ConnectionError("down")):
            with patch("automator.time.sleep"):
                with pytest.raises(RuntimeError, match="failed after"):
                    automator.upload_to_facebook(sample_videos[0], "pg", "tok")

    def test_timeout_retry(self, sample_videos):
        import requests as req_lib
        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {"id": "777"}
        with patch("automator.requests.post", side_effect=[req_lib.Timeout(), ok_resp]):
            with patch("automator.time.sleep"):
                result = automator.upload_to_facebook(sample_videos[0], "pg", "tok")
        assert result["id"] == "777"


# ── Main integration test ──────────────────────────────────────────────

class TestMain:
    def test_main_skip_upload_when_no_token(self, monkeypatch, tmp_dir):
        """main() merges and skips upload when token is placeholder."""
        # Create a separate working dir to avoid SameFileError
        work_dir = tmp_dir / "work"
        work_dir.mkdir()
        monkeypatch.setattr(automator, "BASE_DIR", work_dir)

        # Create videos in the work dir
        _make_color_clip(work_dir / "session1.mp4", (320, 240), (255, 0, 0), 5)
        _make_color_clip(work_dir / "session2.mp4", (320, 240), (0, 0, 255), 5)

        cfg = {
            "page_access_token": "your_page_access_token_here",
            "page_id": "pg",
            "merged_duration": 8,
            "crossfade_duration": 0.5,
            "output_filename": "merged_output.mp4",
            "video_title": "t",
            "video_description": "d",
        }
        (work_dir / "config.json").write_text(json.dumps(cfg))
        monkeypatch.delenv("PAGE_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("PAGE_ID", raising=False)

        with pytest.raises(SystemExit) as exc_info:
            automator.main()
        assert exc_info.value.code == 0
        assert (work_dir / "merged_output.mp4").exists()
