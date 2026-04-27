"""
Database Service for FB Viral Automator
Handles all PostgreSQL/Neon database operations
"""

import os
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
import asyncio

try:
    import asyncpg
except ImportError:
    asyncpg = None

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor, Json
except ImportError:
    psycopg2 = None

logger = logging.getLogger(__name__)


@dataclass
class TrendingTopic:
    id: Optional[str] = None
    platform: str = ""
    keyword: str = ""
    trend_score: float = 0.0
    hashtags: List[str] = None
    discovered_at: datetime = None
    expires_at: datetime = None
    metadata: Dict = None


@dataclass
class AIScript:
    id: Optional[str] = None
    topic_id: Optional[str] = None
    title: str = ""
    script_text: str = ""
    caption: str = ""
    hashtags: List[str] = None
    target_duration_sec: int = 30
    tone: str = "engaging"
    llm_model: str = "groq/llama-3.3-70b-versatile"
    generation_params: Dict = None


@dataclass
class Content:
    id: Optional[str] = None
    script_id: Optional[str] = None
    status: str = "pending"
    video_prompt: str = ""
    video_service: str = "runwayml"
    video_url: str = ""
    video_local_path: str = ""
    tts_service: str = "elevenlabs"
    audio_url: str = ""
    audio_local_path: str = ""
    final_video_path: str = ""
    duration_sec: float = 0.0
    resolution: str = "1080x1920"
    file_size_bytes: int = 0
    validation_passed: bool = False
    validation_errors: List = None
    safety_score: float = 0.0
    metadata: Dict = None


@dataclass
class Post:
    id: Optional[str] = None
    content_id: Optional[str] = None
    platform: str = ""
    post_id: str = ""
    post_url: str = ""
    caption: str = ""
    hashtags: List[str] = None
    scheduled_at: datetime = None
    published_at: datetime = None
    status: str = "scheduled"
    error_message: str = ""
    retry_count: int = 0
    metadata: Dict = None


@dataclass
class Analytics:
    id: Optional[str] = None
    post_id: Optional[str] = None
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    engagement_rate: float = 0.0
    virality_score: float = 0.0
    fetched_at: datetime = None
    hours_since_post: int = 0
    raw_data: Dict = None


class DatabaseService:
    """
    Database service for managing all pipeline data.
    Supports both sync (psycopg2) and async (asyncpg) operations.
    """

    # Allowed column names for dynamic UPDATE queries (prevents SQL injection)
    _CONTENT_COLUMNS = frozenset({
        "status", "video_prompt", "video_service", "video_url",
        "video_local_path", "tts_service", "audio_url", "audio_local_path",
        "final_video_path", "duration_sec", "resolution", "file_size_bytes",
        "validation_passed", "validation_errors", "safety_score", "metadata",
    })
    _POST_COLUMNS = frozenset({
        "status", "post_id", "post_url", "caption", "hashtags",
        "scheduled_at", "published_at", "error_message", "retry_count",
        "metadata",
    })

    def __init__(self, database_url: Optional[str] = None):
        self.database_url = database_url or os.getenv("DATABASE_URL")
        if not self.database_url:
            raise ValueError("DATABASE_URL environment variable is required")

        self._conn = None
        self._async_pool = None

    # ==========================================
    # CONNECTION MANAGEMENT
    # ==========================================

    def connect(self):
        """Establish synchronous database connection with health check"""
        if psycopg2 is None:
            raise ImportError("psycopg2 is required for sync operations")

        if self._conn is not None and not self._conn.closed:
            try:
                with self._conn.cursor() as cur:
                    cur.execute("SELECT 1")
                return self._conn
            except Exception:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

        self._conn = psycopg2.connect(self.database_url)
        return self._conn
    
    def close(self):
        """Close database connection"""
        if self._conn and not self._conn.closed:
            self._conn.close()
    
    async def connect_async(self):
        """Establish async connection pool"""
        if asyncpg is None:
            raise ImportError("asyncpg is required for async operations")
        
        if self._async_pool is None:
            self._async_pool = await asyncpg.create_pool(self.database_url)
        return self._async_pool
    
    async def close_async(self):
        """Close async connection pool"""
        if self._async_pool:
            await self._async_pool.close()
    
    def execute_script(self, script_path: str) -> bool:
        """Execute a SQL script file"""
        try:
            with open(script_path, 'r') as f:
                sql = f.read()
            
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(sql)
            conn.commit()
            logger.info(f"Successfully executed script: {script_path}")
            return True
        except Exception as e:
            logger.error(f"Error executing script {script_path}: {e}")
            if self._conn:
                self._conn.rollback()
            return False
    
    # ==========================================
    # TRENDING TOPICS
    # ==========================================
    
    def save_trending_topic(self, topic: TrendingTopic) -> str:
        """Save a trending topic and return its ID"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO trending_topics (platform, keyword, trend_score, hashtags, expires_at, metadata)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                topic.platform,
                topic.keyword,
                topic.trend_score,
                topic.hashtags or [],
                topic.expires_at or datetime.now() + timedelta(hours=24),
                Json(topic.metadata or {})
            ))
            result = cur.fetchone()
            conn.commit()
            return str(result['id'])
    
    def get_active_trends(self, platform: Optional[str] = None, limit: int = 10) -> List[TrendingTopic]:
        """Get active trending topics"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = """
                SELECT * FROM trending_topics 
                WHERE (expires_at IS NULL OR expires_at > NOW())
            """
            params = []
            
            if platform:
                query += " AND platform = %s"
                params.append(platform)
            
            query += " ORDER BY trend_score DESC, discovered_at DESC LIMIT %s"
            params.append(limit)
            
            cur.execute(query, params)
            rows = cur.fetchall()
            
            return [TrendingTopic(
                id=str(row['id']),
                platform=row['platform'],
                keyword=row['keyword'],
                trend_score=float(row['trend_score']),
                hashtags=row['hashtags'],
                discovered_at=row['discovered_at'],
                expires_at=row['expires_at'],
                metadata=row['metadata']
            ) for row in rows]
    
    # ==========================================
    # AI SCRIPTS
    # ==========================================
    
    def save_script(self, script: AIScript) -> str:
        """Save an AI-generated script"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO ai_scripts (topic_id, title, script_text, caption, hashtags, 
                                        target_duration_sec, tone, llm_model, generation_params)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                script.topic_id,
                script.title,
                script.script_text,
                script.caption,
                script.hashtags or [],
                script.target_duration_sec,
                script.tone,
                script.llm_model,
                Json(script.generation_params or {})
            ))
            result = cur.fetchone()
            conn.commit()
            return str(result['id'])
    
    def get_script(self, script_id: str) -> Optional[AIScript]:
        """Get a script by ID"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM ai_scripts WHERE id = %s", (script_id,))
            row = cur.fetchone()
            
            if row:
                return AIScript(
                    id=str(row['id']),
                    topic_id=str(row['topic_id']) if row['topic_id'] else None,
                    title=row['title'],
                    script_text=row['script_text'],
                    caption=row['caption'],
                    hashtags=row['hashtags'],
                    target_duration_sec=row['target_duration_sec'],
                    tone=row['tone'],
                    llm_model=row['llm_model'],
                    generation_params=row['generation_params']
                )
            return None
    
    # ==========================================
    # CONTENT
    # ==========================================
    
    def save_content(self, content: Content) -> str:
        """Save content record"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO content (script_id, status, video_prompt, video_service, 
                                    tts_service, resolution, metadata)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                content.script_id,
                content.status,
                content.video_prompt,
                content.video_service,
                content.tts_service,
                content.resolution,
                Json(content.metadata or {})
            ))
            result = cur.fetchone()
            conn.commit()
            return str(result['id'])
    
    def update_content(self, content_id: str, updates: Dict[str, Any]) -> bool:
        """Update content record with given fields (column-whitelist enforced)"""
        if not updates:
            return True

        conn = self.connect()

        set_clauses = []
        values = []
        for key, value in updates.items():
            if key not in self._CONTENT_COLUMNS:
                raise ValueError(f"Column '{key}' is not allowed for content updates")
            set_clauses.append(f"{key} = %s")
            if isinstance(value, (dict, list)):
                values.append(Json(value))
            else:
                values.append(value)

        values.append(content_id)

        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE content SET {', '.join(set_clauses)}, updated_at = NOW() WHERE id = %s",
                values,
            )
            conn.commit()
            return cur.rowcount > 0
    
    def get_content(self, content_id: str) -> Optional[Content]:
        """Get content by ID"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM content WHERE id = %s", (content_id,))
            row = cur.fetchone()
            
            if row:
                return Content(
                    id=str(row['id']),
                    script_id=str(row['script_id']) if row['script_id'] else None,
                    status=row['status'],
                    video_prompt=row['video_prompt'] or "",
                    video_service=row['video_service'],
                    video_url=row['video_url'] or "",
                    video_local_path=row['video_local_path'] or "",
                    tts_service=row['tts_service'],
                    audio_url=row['audio_url'] or "",
                    audio_local_path=row['audio_local_path'] or "",
                    final_video_path=row['final_video_path'] or "",
                    duration_sec=float(row['duration_sec']) if row['duration_sec'] else 0.0,
                    resolution=row['resolution'],
                    file_size_bytes=row['file_size_bytes'] or 0,
                    validation_passed=row['validation_passed'],
                    validation_errors=row['validation_errors'],
                    safety_score=float(row['safety_score']) if row['safety_score'] else 0.0,
                    metadata=row['metadata']
                )
            return None
    
    def get_pending_content(self, limit: int = 10) -> List[Content]:
        """Get content waiting to be processed"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT * FROM content 
                WHERE status IN ('pending', 'generating', 'processing')
                ORDER BY created_at ASC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()
            
            return [Content(
                id=str(row['id']),
                script_id=str(row['script_id']) if row['script_id'] else None,
                status=row['status'],
                video_prompt=row['video_prompt'] or "",
                video_service=row['video_service'],
                metadata=row['metadata']
            ) for row in rows]
    
    # ==========================================
    # POSTS
    # ==========================================
    
    def save_post(self, post: Post) -> str:
        """Save a post record"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO posts (content_id, platform, caption, hashtags, scheduled_at, status, metadata)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                post.content_id,
                post.platform,
                post.caption,
                post.hashtags or [],
                post.scheduled_at,
                post.status,
                Json(post.metadata or {})
            ))
            result = cur.fetchone()
            conn.commit()
            return str(result['id'])
    
    def update_post(self, post_id: str, updates: Dict[str, Any]) -> bool:
        """Update post record (column-whitelist enforced)"""
        if not updates:
            return True

        conn = self.connect()
        set_clauses = []
        values = []

        for key, value in updates.items():
            if key not in self._POST_COLUMNS:
                raise ValueError(f"Column '{key}' is not allowed for post updates")
            set_clauses.append(f"{key} = %s")
            if isinstance(value, (dict, list)):
                values.append(Json(value))
            else:
                values.append(value)

        values.append(post_id)

        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE posts SET {', '.join(set_clauses)} WHERE id = %s",
                values,
            )
            conn.commit()
            return cur.rowcount > 0
    
    def get_scheduled_posts(self, platform: Optional[str] = None) -> List[Post]:
        """Get posts scheduled for publishing"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = """
                SELECT * FROM posts 
                WHERE status = 'scheduled' AND scheduled_at <= NOW()
            """
            params = []
            
            if platform:
                query += " AND platform = %s"
                params.append(platform)
            
            query += " ORDER BY scheduled_at ASC"
            
            cur.execute(query, params)
            rows = cur.fetchall()
            
            return [Post(
                id=str(row['id']),
                content_id=str(row['content_id']) if row['content_id'] else None,
                platform=row['platform'],
                post_id=row['post_id'] or "",
                post_url=row['post_url'] or "",
                caption=row['caption'] or "",
                hashtags=row['hashtags'],
                scheduled_at=row['scheduled_at'],
                published_at=row['published_at'],
                status=row['status'],
                error_message=row['error_message'] or "",
                retry_count=row['retry_count'],
                metadata=row['metadata']
            ) for row in rows]
    
    # ==========================================
    # ANALYTICS
    # ==========================================
    
    def save_analytics(self, analytics: Analytics) -> str:
        """Save analytics data"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO analytics (post_id, views, likes, comments, shares, saves,
                                       engagement_rate, virality_score, hours_since_post, raw_data)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                analytics.post_id,
                analytics.views,
                analytics.likes,
                analytics.comments,
                analytics.shares,
                analytics.saves,
                analytics.engagement_rate,
                analytics.virality_score,
                analytics.hours_since_post,
                Json(analytics.raw_data or {})
            ))
            result = cur.fetchone()
            conn.commit()
            return str(result['id'])
    
    def get_post_analytics(self, post_id: str) -> List[Analytics]:
        """Get all analytics for a post"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT * FROM analytics WHERE post_id = %s ORDER BY fetched_at DESC
            """, (post_id,))
            rows = cur.fetchall()
            
            return [Analytics(
                id=str(row['id']),
                post_id=str(row['post_id']),
                views=row['views'],
                likes=row['likes'],
                comments=row['comments'],
                shares=row['shares'],
                saves=row['saves'],
                engagement_rate=float(row['engagement_rate']),
                virality_score=float(row['virality_score']),
                fetched_at=row['fetched_at'],
                hours_since_post=row['hours_since_post'],
                raw_data=row['raw_data']
            ) for row in rows]
    
    # ==========================================
    # PEAK HOURS & SMART SCHEDULING
    # ==========================================
    
    def get_best_posting_time(self, platform: str, after: datetime = None) -> datetime:
        """Get the next optimal posting time for a platform"""
        if after is None:
            after = datetime.now()
        
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get peak hours for the next 7 days
            cur.execute("""
                SELECT day_of_week, hour, engagement_score
                FROM peak_hours
                WHERE platform = %s
                ORDER BY engagement_score DESC
                LIMIT 21
            """, (platform,))
            rows = cur.fetchall()
            
            if not rows:
                # Default to tomorrow at 9 AM if no data
                return after.replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=1)
            
            # Find the next available slot
            for row in rows:
                target_day = row['day_of_week']
                target_hour = row['hour']
                
                # Calculate days until target day
                current_day = after.weekday()
                # Convert from Python weekday (Mon=0) to our format (Sun=0)
                current_day = (current_day + 1) % 7
                
                days_until = (target_day - current_day) % 7
                if days_until == 0 and after.hour >= target_hour:
                    days_until = 7
                
                target_time = after.replace(
                    hour=target_hour, 
                    minute=0, 
                    second=0, 
                    microsecond=0
                ) + timedelta(days=days_until)
                
                if target_time > after:
                    return target_time
            
            # Fallback
            return after + timedelta(hours=1)
    
    def update_peak_hours_from_analytics(self, platform: str):
        """Update peak hours based on actual analytics data"""
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute("""
                WITH hourly_performance AS (
                    SELECT 
                        EXTRACT(DOW FROM p.published_at) as day_of_week,
                        EXTRACT(HOUR FROM p.published_at) as hour,
                        AVG(a.engagement_rate) as avg_engagement,
                        COUNT(*) as sample_count
                    FROM posts p
                    JOIN analytics a ON p.id = a.post_id
                    WHERE p.platform = %s
                      AND p.published_at IS NOT NULL
                      AND a.views > 100
                    GROUP BY day_of_week, hour
                    HAVING COUNT(*) >= 3
                )
                INSERT INTO peak_hours (platform, day_of_week, hour, engagement_score, sample_size, last_updated)
                SELECT 
                    %s,
                    day_of_week::int,
                    hour::int,
                    avg_engagement * 100,
                    sample_count,
                    NOW()
                FROM hourly_performance
                ON CONFLICT (platform, day_of_week, hour) 
                DO UPDATE SET 
                    engagement_score = EXCLUDED.engagement_score,
                    sample_size = EXCLUDED.sample_size,
                    last_updated = NOW()
            """, (platform, platform))
            conn.commit()
    
    # ==========================================
    # AI LEARNING & FEEDBACK LOOP
    # ==========================================
    
    def save_insight(self, insight_type: str, insight_data: Dict, 
                     recommendations: List = None, confidence: float = 0.5) -> str:
        """Save an AI learning insight"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO ai_learning (insight_type, insight_data, recommendations, 
                                         confidence_score, valid_until)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
            """, (
                insight_type,
                Json(insight_data),
                Json(recommendations or []),
                confidence,
                datetime.now() + timedelta(days=7)
            ))
            result = cur.fetchone()
            conn.commit()
            return str(result['id'])
    
    def get_active_insights(self, insight_type: Optional[str] = None) -> List[Dict]:
        """Get active AI learning insights"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = """
                SELECT * FROM ai_learning
                WHERE is_active = TRUE
                  AND (valid_until IS NULL OR valid_until > NOW())
            """
            params = []
            
            if insight_type:
                query += " AND insight_type = %s"
                params.append(insight_type)
            
            query += " ORDER BY confidence_score DESC, created_at DESC"
            
            cur.execute(query, params)
            return [dict(row) for row in cur.fetchall()]
    
    def analyze_content_performance(self) -> Dict:
        """Analyze overall content performance for optimization"""
        conn = self.connect()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    s.tone,
                    AVG(a.engagement_rate) as avg_engagement,
                    AVG(a.virality_score) as avg_virality,
                    COUNT(DISTINCT p.id) as total_posts,
                    SUM(a.views) as total_views
                FROM ai_scripts s
                JOIN content c ON s.id = c.script_id
                JOIN posts p ON c.id = p.content_id
                JOIN analytics a ON p.id = a.post_id
                WHERE p.status = 'published'
                GROUP BY s.tone
                HAVING COUNT(*) >= 5
                ORDER BY avg_engagement DESC
            """)
            tone_performance = cur.fetchall()
            
            cur.execute("""
                SELECT 
                    unnest(s.hashtags) as hashtag,
                    AVG(a.engagement_rate) as avg_engagement,
                    COUNT(*) as usage_count
                FROM ai_scripts s
                JOIN content c ON s.id = c.script_id
                JOIN posts p ON c.id = p.content_id
                JOIN analytics a ON p.id = a.post_id
                WHERE p.status = 'published'
                GROUP BY hashtag
                HAVING COUNT(*) >= 3
                ORDER BY avg_engagement DESC
                LIMIT 20
            """)
            hashtag_performance = cur.fetchall()
            
            return {
                'tone_performance': [dict(r) for r in tone_performance],
                'top_hashtags': [dict(r) for r in hashtag_performance]
            }
