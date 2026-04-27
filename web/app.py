"""
FB Viral Automator — Web Dashboard
FastAPI application serving the dashboard UI and REST API.
"""

import json
import logging
import os
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

# Ensure project root is on sys.path so existing services can be imported
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("web.dashboard")

# ── FastAPI app ─────────────────────────────────────────────────

app = FastAPI(title="FB Viral Automator", version="1.0.0")

STATIC_DIR = Path(__file__).resolve().parent / "static"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


# ── Helpers — lazy service initialisation ───────────────────────

_db = None
_config = None


def _load_config() -> dict:
    global _config
    if _config is None:
        cfg_path = PROJECT_ROOT / "config.json"
        if cfg_path.exists():
            with open(cfg_path) as f:
                _config = json.load(f)
        else:
            _config = {}
    return _config


def _get_db():
    """Return a DatabaseService singleton (lazy)."""
    global _db
    if _db is not None:
        return _db
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        return None
    try:
        from services.database import DatabaseService
        _db = DatabaseService(database_url)
        return _db
    except Exception as exc:
        logger.warning("Cannot connect to database: %s", exc)
        return None


# ── Pydantic models ─────────────────────────────────────────────

class PipelineRunRequest(BaseModel):
    mock_mode: bool = True


class DiscoverRequest(BaseModel):
    platforms: List[str] = ["tiktok", "facebook", "youtube"]
    keywords: List[str] = []
    limit: int = 10


class PublishRequest(BaseModel):
    content_id: str
    platforms: List[str] = ["facebook"]
    caption: str = ""
    schedule_minutes: int = 0


class SettingsUpdate(BaseModel):
    platforms: Optional[List[str]] = None
    niche_keywords: Optional[List[str]] = None
    content_tones: Optional[List[str]] = None
    video_duration_sec: Optional[int] = None
    aspect_ratio: Optional[str] = None
    mock_mode: Optional[bool] = None
    auto_publish: Optional[bool] = None
    safety_threshold: Optional[float] = None


# ══════════════════════════════════════════════════════════════════
# PAGES (HTML)
# ══════════════════════════════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
async def page_dashboard(request: Request):
    return templates.TemplateResponse(request, "dashboard.html")


@app.get("/trends", response_class=HTMLResponse)
async def page_trends(request: Request):
    return templates.TemplateResponse(request, "trends.html")


@app.get("/content", response_class=HTMLResponse)
async def page_content(request: Request):
    return templates.TemplateResponse(request, "content.html")


@app.get("/publishing", response_class=HTMLResponse)
async def page_publishing(request: Request):
    return templates.TemplateResponse(request, "publishing.html")


@app.get("/analytics", response_class=HTMLResponse)
async def page_analytics(request: Request):
    return templates.TemplateResponse(request, "analytics.html")


@app.get("/settings", response_class=HTMLResponse)
async def page_settings(request: Request):
    return templates.TemplateResponse(request, "settings.html")


# ══════════════════════════════════════════════════════════════════
# API — Dashboard
# ══════════════════════════════════════════════════════════════════

@app.get("/api/dashboard/stats")
async def api_dashboard_stats():
    db = _get_db()
    if db is None:
        return {
            "total_trends": 0,
            "total_scripts": 0,
            "total_content": 0,
            "total_posts": 0,
            "published_posts": 0,
            "avg_engagement": 0.0,
            "db_connected": False,
        }

    try:
        conn = db.connect()
        stats = {}
        with conn.cursor() as cur:
            for table, key in [
                ("trending_topics", "total_trends"),
                ("ai_scripts", "total_scripts"),
                ("content", "total_content"),
                ("posts", "total_posts"),
            ]:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                stats[key] = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM posts WHERE status = 'published'")
            stats["published_posts"] = cur.fetchone()[0]

            cur.execute("SELECT COALESCE(AVG(engagement_rate), 0) FROM analytics")
            stats["avg_engagement"] = round(float(cur.fetchone()[0]) * 100, 2)

        stats["db_connected"] = True
        return stats
    except Exception as exc:
        logger.error("Error fetching stats: %s", exc)
        return {"db_connected": False, "error": str(exc)}


@app.get("/api/dashboard/recent-activity")
async def api_recent_activity():
    db = _get_db()
    if db is None:
        return []

    try:
        conn = db.connect()
        with conn.cursor() as cur:
            cur.execute("""
                (SELECT 'trend' as type, keyword as title, platform, 
                        created_at, trend_score as score
                 FROM trending_topics ORDER BY created_at DESC LIMIT 5)
                UNION ALL
                (SELECT 'post' as type, caption as title, platform,
                        created_at, 0 as score
                 FROM posts ORDER BY created_at DESC LIMIT 5)
                ORDER BY created_at DESC LIMIT 10
            """)
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return [
                {cols[i]: (v.isoformat() if isinstance(v, datetime) else v)
                 for i, v in enumerate(row)}
                for row in rows
            ]
    except Exception as exc:
        logger.error("Error fetching activity: %s", exc)
        return []


# ══════════════════════════════════════════════════════════════════
# API — Trends
# ══════════════════════════════════════════════════════════════════

@app.get("/api/trends")
async def api_get_trends(platform: Optional[str] = None, limit: int = 20):
    db = _get_db()
    if db is None:
        return []

    try:
        trends = db.get_active_trends(platform=platform, limit=limit)
        return [
            {
                "id": t.id,
                "keyword": t.keyword,
                "platform": t.platform,
                "trend_score": float(t.trend_score),
                "hashtags": t.hashtags or [],
                "discovered_at": t.discovered_at.isoformat() if t.discovered_at else None,
            }
            for t in trends
        ]
    except Exception as exc:
        logger.error("Error fetching trends: %s", exc)
        return []


@app.post("/api/trends/discover")
async def api_discover_trends(req: DiscoverRequest):
    try:
        from services.trend_scraper import TrendScraper, MockTrendScraper

        cfg = _load_config()
        mock = cfg.get("pipeline", {}).get("mock_mode", True)

        scraper = MockTrendScraper() if mock else TrendScraper()
        trends = scraper.discover_trends(
            platforms=req.platforms,
            keywords=req.keywords or cfg.get("niche_keywords", []),
            limit=req.limit,
        )

        db = _get_db()
        saved = 0
        if db:
            for t in trends:
                try:
                    db.save_trending_topic(t)
                    saved += 1
                except Exception:
                    pass

        return {
            "discovered": len(trends),
            "saved": saved,
            "trends": [
                {
                    "keyword": t.keyword,
                    "platform": t.platform,
                    "trend_score": float(t.trend_score),
                    "hashtags": t.hashtags or [],
                }
                for t in trends
            ],
        }
    except Exception as exc:
        logger.error("Error discovering trends: %s", exc)
        raise HTTPException(500, str(exc))


# ══════════════════════════════════════════════════════════════════
# API — Content
# ══════════════════════════════════════════════════════════════════

@app.get("/api/content")
async def api_get_content(status: Optional[str] = None, limit: int = 20):
    db = _get_db()
    if db is None:
        return []

    try:
        conn = db.connect()
        with conn.cursor() as cur:
            query = """
                SELECT c.id, c.status, c.video_service, c.tts_service,
                       c.duration_sec, c.resolution, c.validation_passed,
                       c.safety_score, c.created_at,
                       s.title as script_title, s.tone
                FROM content c
                LEFT JOIN ai_scripts s ON c.script_id = s.id
            """
            params = []
            if status:
                query += " WHERE c.status = %s"
                params.append(status)
            query += " ORDER BY c.created_at DESC LIMIT %s"
            params.append(limit)

            cur.execute(query, params)
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return [
                {cols[i]: (v.isoformat() if isinstance(v, datetime) else
                           float(v) if isinstance(v, __import__('decimal').Decimal) else v)
                 for i, v in enumerate(row)}
                for row in rows
            ]
    except Exception as exc:
        logger.error("Error fetching content: %s", exc)
        return []


@app.get("/api/scripts")
async def api_get_scripts(limit: int = 20):
    db = _get_db()
    if db is None:
        return []

    try:
        conn = db.connect()
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, title, caption, tone, hashtags,
                       target_duration_sec, created_at
                FROM ai_scripts
                ORDER BY created_at DESC LIMIT %s
            """, (limit,))
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return [
                {cols[i]: (v.isoformat() if isinstance(v, datetime) else v)
                 for i, v in enumerate(row)}
                for row in rows
            ]
    except Exception as exc:
        logger.error("Error fetching scripts: %s", exc)
        return []


# ══════════════════════════════════════════════════════════════════
# API — Publishing
# ══════════════════════════════════════════════════════════════════

@app.get("/api/posts")
async def api_get_posts(
    platform: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 20,
):
    db = _get_db()
    if db is None:
        return []

    try:
        conn = db.connect()
        with conn.cursor() as cur:
            query = "SELECT * FROM posts WHERE 1=1"
            params: list = []

            if platform:
                query += " AND platform = %s"
                params.append(platform)
            if status:
                query += " AND status = %s"
                params.append(status)

            query += " ORDER BY created_at DESC LIMIT %s"
            params.append(limit)

            cur.execute(query, params)
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return [
                {cols[i]: (v.isoformat() if isinstance(v, datetime) else v)
                 for i, v in enumerate(row)}
                for row in rows
            ]
    except Exception as exc:
        logger.error("Error fetching posts: %s", exc)
        return []


@app.post("/api/pipeline/run")
async def api_run_pipeline(req: PipelineRunRequest):
    """Trigger a full pipeline run in background."""
    try:
        from pipeline.orchestrator import PipelineOrchestrator

        cfg = _load_config()
        cfg.setdefault("pipeline", {})["mock_mode"] = req.mock_mode

        orchestrator = PipelineOrchestrator(config=cfg, mock_mode=req.mock_mode)

        def _run():
            try:
                result = orchestrator.run_full_pipeline()
                logger.info(
                    "Pipeline finished: %s topics, %s scripts, %s videos",
                    result.topics_discovered,
                    result.scripts_generated,
                    result.videos_created,
                )
            except Exception as exc:
                logger.error("Pipeline error: %s", exc)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()

        return {"status": "started", "mock_mode": req.mock_mode}
    except Exception as exc:
        logger.error("Error starting pipeline: %s", exc)
        raise HTTPException(500, str(exc))


# ══════════════════════════════════════════════════════════════════
# API — Analytics
# ══════════════════════════════════════════════════════════════════

@app.get("/api/analytics/overview")
async def api_analytics_overview():
    db = _get_db()
    if db is None:
        return {"total_views": 0, "total_likes": 0, "total_shares": 0,
                "avg_engagement": 0, "top_posts": []}

    try:
        conn = db.connect()
        with conn.cursor() as cur:
            cur.execute("""
                SELECT COALESCE(SUM(views), 0),
                       COALESCE(SUM(likes), 0),
                       COALESCE(SUM(comments), 0),
                       COALESCE(SUM(shares), 0),
                       COALESCE(AVG(engagement_rate), 0)
                FROM analytics
            """)
            row = cur.fetchone()

            cur.execute("""
                SELECT p.id, p.platform, p.caption,
                       a.views, a.likes, a.shares,
                       a.engagement_rate, a.virality_score
                FROM posts p
                JOIN analytics a ON p.id = a.post_id
                ORDER BY a.virality_score DESC
                LIMIT 5
            """)
            top_cols = [d[0] for d in cur.description]
            top_rows = cur.fetchall()

            return {
                "total_views": row[0],
                "total_likes": row[1],
                "total_comments": row[2],
                "total_shares": row[3],
                "avg_engagement": round(float(row[4]) * 100, 2),
                "top_posts": [
                    {top_cols[i]: (float(v) if isinstance(v, __import__('decimal').Decimal) else v)
                     for i, v in enumerate(r)}
                    for r in top_rows
                ],
            }
    except Exception as exc:
        logger.error("Error fetching analytics: %s", exc)
        return {"error": str(exc)}


@app.get("/api/analytics/performance")
async def api_analytics_performance():
    db = _get_db()
    if db is None:
        return {"tone_performance": [], "top_hashtags": []}

    try:
        return db.analyze_content_performance()
    except Exception as exc:
        logger.error("Error analyzing performance: %s", exc)
        return {"tone_performance": [], "top_hashtags": []}


# ══════════════════════════════════════════════════════════════════
# API — Settings
# ══════════════════════════════════════════════════════════════════

@app.get("/api/settings")
async def api_get_settings():
    cfg = _load_config()
    env_status = {
        "DATABASE_URL": bool(os.getenv("DATABASE_URL")),
        "GROQ_API_KEY": bool(os.getenv("GROQ_API_KEY")),
        "RUNWAYML_API_KEY": bool(os.getenv("RUNWAYML_API_KEY")),
        "ELEVENLABS_API_KEY": bool(os.getenv("ELEVENLABS_API_KEY")),
        "AYRSHARE_API_KEY": bool(os.getenv("AYRSHARE_API_KEY")),
        "FACEBOOK_ACCESS_TOKEN": bool(os.getenv("FACEBOOK_ACCESS_TOKEN")),
        "RAPIDAPI_KEY": bool(os.getenv("RAPIDAPI_KEY")),
    }
    return {
        "config": cfg,
        "env_status": env_status,
        "db_connected": _get_db() is not None,
    }


@app.put("/api/settings")
async def api_update_settings(update: SettingsUpdate):
    global _config
    cfg = _load_config()

    updates = update.model_dump(exclude_none=True)
    for key, value in updates.items():
        if key == "mock_mode":
            cfg.setdefault("pipeline", {})["mock_mode"] = value
        elif key == "auto_publish":
            cfg.setdefault("pipeline", {})["auto_publish"] = value
        else:
            cfg[key] = value

    cfg_path = PROJECT_ROOT / "config.json"
    with open(cfg_path, "w") as f:
        json.dump(cfg, f, indent=2)

    _config = cfg
    return {"status": "updated", "config": cfg}


# ══════════════════════════════════════════════════════════════════
# Health check
# ══════════════════════════════════════════════════════════════════

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "db_connected": _get_db() is not None,
    }
