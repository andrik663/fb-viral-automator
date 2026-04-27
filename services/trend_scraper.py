"""
Trend Scraper Service for FB Viral Automator
Discovers trending topics from TikTok, Facebook Reels, and YouTube Shorts
"""

import json
import logging
import math
import os
import re
import time
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import requests

logger = logging.getLogger(__name__)


@dataclass
class TrendingTopic:
    """Container for a discovered trending topic"""
    keyword: str
    platform: str
    trend_score: float = 0.0
    hashtags: List[str] = field(default_factory=list)
    view_count: int = 0
    engagement_rate: float = 0.0
    growth_rate: float = 0.0  # How fast it's growing
    category: str = ""
    region: str = "global"
    discovered_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime = None
    metadata: Dict = field(default_factory=dict)
    
    def __post_init__(self):
        if self.expires_at is None:
            # Trends typically expire within 24-48 hours
            self.expires_at = self.discovered_at + timedelta(hours=24)


class TrendScraper:
    """
    Multi-platform trend discovery service.
    Scrapes trending topics from TikTok, Facebook, and YouTube.
    """
    
    # RapidAPI endpoints for trend data
    RAPIDAPI_HOST = "tiktok-scraper7.p.rapidapi.com"
    
    def __init__(
        self,
        rapidapi_key: Optional[str] = None,
        tiktok_api_key: Optional[str] = None
    ):
        self.rapidapi_key = rapidapi_key or os.getenv("RAPIDAPI_KEY")
        self.tiktok_api_key = tiktok_api_key or os.getenv("TIKTOK_API_KEY")
        
        self.rapidapi_headers = {
            "X-RapidAPI-Key": self.rapidapi_key,
            "X-RapidAPI-Host": self.RAPIDAPI_HOST
        } if self.rapidapi_key else {}
    
    def discover_trends(
        self,
        platforms: List[str] = None,
        keywords: List[str] = None,
        region: str = "US",
        limit: int = 20
    ) -> List[TrendingTopic]:
        """
        Discover trending topics across specified platforms.
        
        Args:
            platforms: List of platforms to scan (tiktok, facebook, youtube)
            keywords: Optional keywords to filter trends by niche
            region: Region code for localized trends
            limit: Maximum trends to return per platform
        
        Returns:
            List of TrendingTopic objects sorted by trend_score
        """
        
        if platforms is None:
            platforms = ["tiktok", "facebook", "youtube"]
        
        all_trends = []
        
        for platform in platforms:
            try:
                if platform == "tiktok":
                    trends = self._get_tiktok_trends(keywords, region, limit)
                elif platform == "facebook":
                    trends = self._get_facebook_trends(keywords, region, limit)
                elif platform == "youtube":
                    trends = self._get_youtube_trends(keywords, region, limit)
                else:
                    logger.warning(f"Unknown platform: {platform}")
                    continue
                
                all_trends.extend(trends)
                
            except Exception as e:
                logger.error(f"Error fetching trends from {platform}: {e}")
        
        # Sort by trend score
        all_trends.sort(key=lambda x: x.trend_score, reverse=True)
        
        return all_trends
    
    def _get_tiktok_trends(
        self,
        keywords: List[str] = None,
        region: str = "US",
        limit: int = 20
    ) -> List[TrendingTopic]:
        """Fetch trending topics from TikTok"""
        
        trends = []
        
        # Method 1: Use RapidAPI TikTok scraper
        if self.rapidapi_key:
            try:
                # Get trending hashtags
                response = requests.get(
                    f"https://{self.RAPIDAPI_HOST}/challenge/list",
                    headers=self.rapidapi_headers,
                    params={"region": region, "count": limit},
                    timeout=30
                )
                
                if response.ok:
                    data = response.json()
                    challenges = data.get("data", {}).get("challengeList", [])
                    
                    for idx, challenge in enumerate(challenges[:limit]):
                        trend_score = self._calculate_trend_score(
                            views=challenge.get("stats", {}).get("viewCount", 0),
                            rank=idx + 1,
                            platform="tiktok"
                        )
                        
                        trends.append(TrendingTopic(
                            keyword=challenge.get("title", ""),
                            platform="tiktok",
                            trend_score=trend_score,
                            hashtags=[f"#{challenge.get('title', '')}"],
                            view_count=challenge.get("stats", {}).get("viewCount", 0),
                            metadata={
                                "challenge_id": challenge.get("id"),
                                "description": challenge.get("desc", "")
                            }
                        ))
                
            except Exception as e:
                logger.error(f"RapidAPI TikTok error: {e}")
        
        # Method 2: Use TikTok Official API (if available)
        if self.tiktok_api_key and not trends:
            try:
                # TikTok Research API endpoint
                response = requests.get(
                    "https://open.tiktokapis.com/v2/research/hashtag/trending/",
                    headers={
                        "Authorization": f"Bearer {self.tiktok_api_key}",
                        "Content-Type": "application/json"
                    },
                    params={"region_code": region},
                    timeout=30
                )
                
                if response.ok:
                    data = response.json()
                    for item in data.get("data", {}).get("hashtags", [])[:limit]:
                        trends.append(TrendingTopic(
                            keyword=item.get("hashtag_name", ""),
                            platform="tiktok",
                            trend_score=item.get("trend_score", 50),
                            hashtags=[f"#{item.get('hashtag_name', '')}"],
                            view_count=item.get("video_count", 0),
                            metadata=item
                        ))
                        
            except Exception as e:
                logger.error(f"TikTok API error: {e}")
        
        # Method 3: Fallback to curated trending topics
        if not trends:
            trends = self._get_fallback_trends("tiktok", keywords)
        
        # Filter by keywords if provided
        if keywords:
            trends = self._filter_by_keywords(trends, keywords)
        
        return trends
    
    def _get_facebook_trends(
        self,
        keywords: List[str] = None,
        region: str = "US",
        limit: int = 20
    ) -> List[TrendingTopic]:
        """Fetch trending topics from Facebook/Meta"""
        
        trends = []
        
        # Facebook Graph API for trending topics (requires business account)
        fb_token = os.getenv("FACEBOOK_ACCESS_TOKEN")
        
        if fb_token:
            try:
                # Search for popular reels content
                response = requests.get(
                    "https://graph.facebook.com/v18.0/search",
                    params={
                        "type": "adinterest",
                        "q": keywords[0] if keywords else "viral",
                        "access_token": fb_token
                    },
                    timeout=30
                )
                
                if response.ok:
                    data = response.json()
                    for item in data.get("data", [])[:limit]:
                        trends.append(TrendingTopic(
                            keyword=item.get("name", ""),
                            platform="facebook",
                            trend_score=item.get("audience_size", 0) / 1000000,
                            hashtags=[],
                            metadata=item
                        ))
                        
            except Exception as e:
                logger.error(f"Facebook API error: {e}")
        
        # Fallback
        if not trends:
            trends = self._get_fallback_trends("facebook", keywords)
        
        if keywords:
            trends = self._filter_by_keywords(trends, keywords)
        
        return trends
    
    def _get_youtube_trends(
        self,
        keywords: List[str] = None,
        region: str = "US",
        limit: int = 20
    ) -> List[TrendingTopic]:
        """Fetch trending topics from YouTube Shorts"""
        
        trends = []
        
        youtube_api_key = os.getenv("YOUTUBE_API_KEY")
        
        if youtube_api_key:
            try:
                # Get trending videos (Shorts are included)
                response = requests.get(
                    "https://www.googleapis.com/youtube/v3/videos",
                    params={
                        "part": "snippet,statistics",
                        "chart": "mostPopular",
                        "regionCode": region,
                        "videoCategoryId": "0",  # All categories
                        "maxResults": limit,
                        "key": youtube_api_key
                    },
                    timeout=30
                )
                
                if response.ok:
                    data = response.json()
                    for idx, item in enumerate(data.get("items", [])):
                        snippet = item.get("snippet", {})
                        stats = item.get("statistics", {})
                        
                        # Extract hashtags from title/description
                        text = f"{snippet.get('title', '')} {snippet.get('description', '')}"
                        hashtags = re.findall(r'#(\w+)', text)
                        
                        trend_score = self._calculate_trend_score(
                            views=int(stats.get("viewCount", 0)),
                            rank=idx + 1,
                            platform="youtube"
                        )
                        
                        trends.append(TrendingTopic(
                            keyword=snippet.get("title", "")[:100],
                            platform="youtube",
                            trend_score=trend_score,
                            hashtags=[f"#{h}" for h in hashtags[:10]],
                            view_count=int(stats.get("viewCount", 0)),
                            category=snippet.get("categoryId", ""),
                            metadata={
                                "video_id": item.get("id"),
                                "channel_title": snippet.get("channelTitle")
                            }
                        ))
                        
            except Exception as e:
                logger.error(f"YouTube API error: {e}")
        
        # Fallback
        if not trends:
            trends = self._get_fallback_trends("youtube", keywords)
        
        if keywords:
            trends = self._filter_by_keywords(trends, keywords)
        
        return trends
    
    def _get_fallback_trends(
        self,
        platform: str,
        keywords: List[str] = None
    ) -> List[TrendingTopic]:
        """
        Get fallback trending topics based on general viral content patterns.
        Used when APIs are unavailable.
        """
        
        # Common evergreen viral topics
        evergreen_topics = [
            {"keyword": "life hacks", "category": "lifestyle", "score": 85},
            {"keyword": "satisfying videos", "category": "entertainment", "score": 90},
            {"keyword": "before and after", "category": "transformation", "score": 88},
            {"keyword": "day in my life", "category": "lifestyle", "score": 82},
            {"keyword": "what I eat in a day", "category": "food", "score": 80},
            {"keyword": "get ready with me", "category": "beauty", "score": 85},
            {"keyword": "POV", "category": "entertainment", "score": 87},
            {"keyword": "storytime", "category": "entertainment", "score": 83},
            {"keyword": "unpopular opinions", "category": "discussion", "score": 86},
            {"keyword": "things nobody tells you", "category": "educational", "score": 84},
            {"keyword": "how to", "category": "educational", "score": 88},
            {"keyword": "money tips", "category": "finance", "score": 89},
            {"keyword": "productivity hacks", "category": "lifestyle", "score": 85},
            {"keyword": "relationship advice", "category": "lifestyle", "score": 82},
            {"keyword": "motivation", "category": "inspirational", "score": 80}
        ]
        
        trends = []
        for topic in evergreen_topics:
            # Add platform-specific hashtags
            hashtags = self._get_platform_hashtags(topic["keyword"], platform)
            
            trends.append(TrendingTopic(
                keyword=topic["keyword"],
                platform=platform,
                trend_score=topic["score"],
                hashtags=hashtags,
                category=topic["category"],
                metadata={"source": "fallback", "evergreen": True}
            ))
        
        return trends
    
    def _get_platform_hashtags(self, keyword: str, platform: str) -> List[str]:
        """Get platform-specific hashtags for a keyword"""
        
        base_hashtags = [f"#{keyword.replace(' ', '')}"]
        
        platform_tags = {
            "tiktok": ["#fyp", "#foryou", "#viral", "#trending"],
            "facebook": ["#reels", "#fbreels", "#viral", "#trending"],
            "youtube": ["#shorts", "#ytshorts", "#viral", "#trending"]
        }
        
        return base_hashtags + platform_tags.get(platform, [])[:3]
    
    def _calculate_trend_score(
        self,
        views: int = 0,
        rank: int = 1,
        platform: str = "tiktok",
        engagement_rate: float = 0
    ) -> float:
        """
        Calculate a normalized trend score (0-100).
        Higher score = more viral potential.
        """
        
        # Base score from rank (top ranks get higher scores)
        rank_score = max(0, 100 - (rank - 1) * 5)
        
        # View score (logarithmic scale)
        if views > 0:
            view_score = min(100, math.log10(views) * 10)
        else:
            view_score = 0
        
        # Platform multiplier (some platforms have higher virality)
        platform_multiplier = {
            "tiktok": 1.0,
            "youtube": 0.95,
            "facebook": 0.9
        }.get(platform, 0.85)
        
        # Combined score
        score = ((rank_score * 0.4) + (view_score * 0.4) + (engagement_rate * 20)) * platform_multiplier
        
        return min(100, max(0, score))
    
    def _filter_by_keywords(
        self,
        trends: List[TrendingTopic],
        keywords: List[str]
    ) -> List[TrendingTopic]:
        """Filter trends to only those matching niche keywords"""
        
        if not keywords:
            return trends
        
        filtered = []
        keywords_lower = [k.lower() for k in keywords]
        
        for trend in trends:
            trend_text = f"{trend.keyword} {' '.join(trend.hashtags)} {trend.category}".lower()
            
            if any(kw in trend_text for kw in keywords_lower):
                filtered.append(trend)
        
        return filtered if filtered else trends  # Return all if no matches
    
    def get_trending_hashtags(
        self,
        platform: str,
        category: str = None,
        limit: int = 30,
        _trends: List[TrendingTopic] = None,
    ) -> List[str]:
        """Get trending hashtags for a platform.

        Accepts an optional pre-fetched trend list to avoid redundant API
        calls when the caller already has trends available.
        """

        if _trends is None:
            _trends = self._get_fallback_trends(platform)

        all_hashtags = []
        for trend in _trends:
            all_hashtags.extend(trend.hashtags)

        seen: set = set()
        unique_hashtags: List[str] = []
        for h in all_hashtags:
            key = h.lower()
            if key not in seen:
                seen.add(key)
                unique_hashtags.append(h)

        return unique_hashtags[:limit]
    
    def analyze_competition(
        self,
        keyword: str,
        platform: str
    ) -> Dict:
        """
        Analyze competition level for a keyword/topic.
        
        Returns:
            Dict with competition metrics and recommendations
        """
        
        # This would typically involve API calls to get content volume
        # For now, return estimated data
        
        return {
            "keyword": keyword,
            "platform": platform,
            "competition_level": "medium",  # low, medium, high
            "estimated_daily_posts": 1000,
            "top_creator_followers": 1000000,
            "difficulty_score": 50,  # 0-100
            "opportunity_score": 70,  # 0-100
            "recommendations": [
                "Add unique angle to stand out",
                "Use trending audio/effects",
                "Post during peak hours"
            ]
        }


class MockTrendScraper(TrendScraper):
    """Mock scraper for testing"""
    
    def __init__(self, *args, **kwargs):
        pass
    
    def discover_trends(self, platforms=None, keywords=None, **kwargs) -> List[TrendingTopic]:
        logger.info("[MOCK] Discovering trends")
        
        return [
            TrendingTopic(
                keyword="life hacks",
                platform="tiktok",
                trend_score=95,
                hashtags=["#lifehacks", "#fyp", "#viral"],
                view_count=10000000
            ),
            TrendingTopic(
                keyword="productivity tips",
                platform="facebook",
                trend_score=88,
                hashtags=["#productivity", "#reels"],
                view_count=5000000
            ),
            TrendingTopic(
                keyword="money saving",
                platform="youtube",
                trend_score=85,
                hashtags=["#moneytips", "#shorts"],
                view_count=8000000
            )
        ]
