"""
Phase 1: Intelligent Discovery
Automatically discovers trending topics and generates AI scripts
"""

import logging
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime

from services.database import DatabaseService, TrendingTopic as DBTrendingTopic, AIScript
from services.trend_scraper import TrendScraper, TrendingTopic
from services.groq_service import GroqService, GeneratedScript

logger = logging.getLogger(__name__)


@dataclass
class DiscoveryResult:
    """Result of the discovery phase"""
    trends_discovered: int = 0
    scripts_generated: int = 0
    topics: List[TrendingTopic] = field(default_factory=list)
    scripts: List[GeneratedScript] = field(default_factory=list)
    script_ids: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


class DiscoveryPhase:
    """
    Phase 1: Intelligent Discovery
    
    This phase:
    1. Scrapes trending topics from TikTok, Facebook, YouTube
    2. Filters trends based on niche keywords from config
    3. Analyzes trend opportunity using AI
    4. Generates complete viral scripts with captions and hashtags
    5. Stores everything in the database for the next phase
    """
    
    def __init__(
        self,
        db: DatabaseService,
        trend_scraper: TrendScraper,
        groq_service: GroqService,
        config: Dict
    ):
        self.db = db
        self.trend_scraper = trend_scraper
        self.groq = groq_service
        self.config = config
        
        # Extract config values
        self.niche_keywords = config.get("niche_keywords", [])
        self.target_platforms = config.get("platforms", ["facebook", "tiktok", "youtube"])
        self.content_tones = config.get("content_tones", ["engaging", "educational"])
        self.target_audience = config.get("target_audience", "general")
        self.video_duration = config.get("video_duration_sec", 30)
        self.scripts_per_trend = config.get("scripts_per_trend", 1)
    
    def run(
        self,
        max_trends: int = 5,
        platforms: List[str] = None,
        force_topics: List[str] = None
    ) -> DiscoveryResult:
        """
        Execute the discovery phase.
        
        Args:
            max_trends: Maximum number of trends to process
            platforms: Override platforms to scan
            force_topics: Manually specify topics instead of scraping
        
        Returns:
            DiscoveryResult with discovered trends and generated scripts
        """
        
        result = DiscoveryResult()
        platforms = platforms or self.target_platforms
        
        logger.info(f"Starting Discovery Phase - Platforms: {platforms}")
        
        # Step 1: Discover trends
        if force_topics:
            # Use manually specified topics
            topics = [
                TrendingTopic(
                    keyword=topic,
                    platform=platforms[0] if platforms else "facebook",
                    trend_score=100,
                    hashtags=[]
                )
                for topic in force_topics
            ]
            logger.info(f"Using {len(topics)} forced topics")
        else:
            # Scrape trends from platforms
            try:
                topics = self.trend_scraper.discover_trends(
                    platforms=platforms,
                    keywords=self.niche_keywords,
                    limit=max_trends * 2  # Get extra for filtering
                )
                logger.info(f"Discovered {len(topics)} potential trends")
            except Exception as e:
                logger.error(f"Trend discovery failed: {e}")
                result.errors.append(f"Trend discovery failed: {e}")
                return result
        
        # Step 2: Filter and rank trends
        filtered_topics = self._filter_and_rank_topics(topics, max_trends)
        result.topics = filtered_topics
        result.trends_discovered = len(filtered_topics)
        
        logger.info(f"Selected {len(filtered_topics)} topics for content generation")
        
        # Step 3: Get AI insights from past performance
        insights = self._get_performance_insights()
        
        # Step 4: Generate scripts for each topic
        for topic in filtered_topics:
            try:
                # Save trend to database
                db_topic = DBTrendingTopic(
                    platform=topic.platform,
                    keyword=topic.keyword,
                    trend_score=topic.trend_score,
                    hashtags=topic.hashtags,
                    metadata=topic.metadata
                )
                topic_id = self.db.save_trending_topic(db_topic)
                
                # Get trending hashtags for this platform
                trending_hashtags = self.trend_scraper.get_trending_hashtags(
                    topic.platform, 
                    limit=15
                )
                
                # Generate script(s) for this topic
                for tone in self.content_tones[:self.scripts_per_trend]:
                    script = self._generate_script(
                        topic=topic,
                        topic_id=topic_id,
                        tone=tone,
                        trending_hashtags=trending_hashtags,
                        insights=insights
                    )
                    
                    if script:
                        result.scripts.append(script)
                        
                        # Save script to database
                        db_script = AIScript(
                            topic_id=topic_id,
                            title=script.title,
                            script_text=script.script,
                            caption=script.caption,
                            hashtags=script.hashtags,
                            target_duration_sec=script.estimated_duration,
                            tone=script.tone,
                            llm_model="groq/llama-3.3-70b-versatile",
                            generation_params=script.metadata
                        )
                        script_id = self.db.save_script(db_script)
                        result.script_ids.append(script_id)
                        result.scripts_generated += 1
                        
                        logger.info(f"Generated script: {script.title[:50]}...")
                
            except Exception as e:
                error_msg = f"Error processing topic '{topic.keyword}': {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)
        
        logger.info(f"Discovery Phase complete - {result.scripts_generated} scripts generated")
        return result
    
    def _filter_and_rank_topics(
        self,
        topics: List[TrendingTopic],
        limit: int
    ) -> List[TrendingTopic]:
        """Filter topics based on relevance and viral potential"""
        
        filtered = []
        
        for topic in topics:
            # Skip if trend score is too low
            if topic.trend_score < 30:
                continue
            
            # Analyze opportunity if we have the capacity
            if len(filtered) < limit:
                try:
                    analysis = self.groq.analyze_trend_opportunity(
                        trend_data={
                            "keyword": topic.keyword,
                            "platform": topic.platform,
                            "trend_score": topic.trend_score,
                            "hashtags": topic.hashtags
                        },
                        niche_keywords=self.niche_keywords
                    )
                    
                    # Skip if recommendation is to skip
                    if analysis.get("recommendation") == "skip":
                        logger.info(f"Skipping topic: {topic.keyword} (AI recommendation)")
                        continue
                    
                    # Adjust trend score based on AI analysis
                    relevance = analysis.get("relevance_score", 50)
                    viral_potential = analysis.get("viral_potential", 50)
                    topic.trend_score = (topic.trend_score + relevance + viral_potential) / 3
                    topic.metadata["ai_analysis"] = analysis
                    
                except Exception as e:
                    logger.warning(f"Could not analyze topic {topic.keyword}: {e}")
                
                filtered.append(topic)
        
        # Sort by adjusted trend score
        filtered.sort(key=lambda x: x.trend_score, reverse=True)
        
        return filtered[:limit]
    
    def _generate_script(
        self,
        topic: TrendingTopic,
        topic_id: str,
        tone: str,
        trending_hashtags: List[str],
        insights: List[Dict]
    ) -> Optional[GeneratedScript]:
        """Generate a viral script for a topic"""
        
        try:
            script = self.groq.generate_viral_script(
                topic=topic.keyword,
                platform=topic.platform,
                tone=tone,
                duration_sec=self.video_duration,
                target_audience=self.target_audience,
                trending_hashtags=trending_hashtags + topic.hashtags,
                insights=insights
            )
            
            return script
            
        except Exception as e:
            logger.error(f"Script generation failed for '{topic.keyword}': {e}")
            return None
    
    def _get_performance_insights(self) -> List[Dict]:
        """Get AI learning insights from past content performance"""
        
        try:
            insights = self.db.get_active_insights()
            
            # Also get content performance analysis
            performance = self.db.analyze_content_performance()
            
            if performance.get("tone_performance"):
                insights.append({
                    "type": "tone_performance",
                    "data": performance["tone_performance"],
                    "recommendation": "Use tones with higher engagement"
                })
            
            if performance.get("top_hashtags"):
                insights.append({
                    "type": "hashtag_effectiveness",
                    "data": performance["top_hashtags"][:10],
                    "recommendation": "Include these high-performing hashtags"
                })
            
            return insights
            
        except Exception as e:
            logger.warning(f"Could not get performance insights: {e}")
            return []
    
    def discover_single_topic(
        self,
        topic: str,
        platform: str = "facebook",
        tone: str = "engaging"
    ) -> Optional[str]:
        """
        Quick method to discover and script a single topic.
        
        Returns:
            Script ID if successful, None otherwise
        """
        
        result = self.run(
            max_trends=1,
            platforms=[platform],
            force_topics=[topic]
        )
        
        if result.script_ids:
            return result.script_ids[0]
        return None
