"""
Phase 4: Omnichannel Distribution & Monitoring
Handles smart scheduling, publishing, and analytics feedback loop
"""

import os
import logging
import requests
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json

from services.database import DatabaseService, Post, Content, Analytics

logger = logging.getLogger(__name__)


@dataclass
class DistributionResult:
    """Result of distribution phase"""
    post_id: str = ""
    platform: str = ""
    status: str = "pending"  # scheduled, publishing, published, failed
    post_url: str = ""
    scheduled_at: datetime = None
    published_at: datetime = None
    error_message: str = ""
    metadata: Dict = field(default_factory=dict)


@dataclass
class AnalyticsSnapshot:
    """Snapshot of post analytics"""
    post_id: str
    platform: str
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    engagement_rate: float = 0.0
    virality_score: float = 0.0
    hours_since_post: int = 0
    fetched_at: datetime = field(default_factory=datetime.now)


class DistributionPhase:
    """
    Phase 4: Omnichannel Distribution & Monitoring
    
    This phase:
    1. Smart scheduling based on peak hours data
    2. Publishing to multiple platforms
    3. Fetching analytics and engagement data
    4. Feeding performance back to AI learning system
    """
    
    def __init__(
        self,
        db: DatabaseService,
        config: Dict
    ):
        self.db = db
        self.config = config
        
        # Platform API clients
        self.ayrshare_api_key = os.getenv("AYRSHARE_API_KEY")
        self.facebook_token = os.getenv("FACEBOOK_ACCESS_TOKEN")
        self.tiktok_token = os.getenv("TIKTOK_ACCESS_TOKEN")
        
        # Config
        self.target_platforms = config.get("platforms", ["facebook"])
        self.auto_schedule = config.get("auto_schedule", True)
        self.schedule_delay_hours = config.get("schedule_delay_hours", 1)
    
    def schedule_content(
        self,
        content_id: str,
        platforms: List[str] = None,
        schedule_time: datetime = None
    ) -> List[DistributionResult]:
        """
        Schedule content for distribution to one or more platforms.
        
        Args:
            content_id: Content ID to distribute
            platforms: Override target platforms
            schedule_time: Override scheduled time (uses smart scheduling if None)
        
        Returns:
            List of DistributionResult for each platform
        """
        
        results = []
        platforms = platforms or self.target_platforms
        
        # Get content
        content = self.db.get_content(content_id)
        if not content:
            return [DistributionResult(
                status="failed",
                error_message=f"Content not found: {content_id}"
            )]
        
        # Check if content is ready
        if not content.validation_passed:
            return [DistributionResult(
                status="failed",
                error_message="Content has not passed validation"
            )]
        
        # Get script for caption and hashtags
        script = self.db.get_script(content.script_id) if content.script_id else None
        
        for platform in platforms:
            try:
                # Determine schedule time
                if schedule_time:
                    post_time = schedule_time
                elif self.auto_schedule:
                    # Use smart scheduling based on peak hours
                    min_time = datetime.now() + timedelta(hours=self.schedule_delay_hours)
                    post_time = self.db.get_best_posting_time(platform, after=min_time)
                else:
                    # Schedule for now + delay
                    post_time = datetime.now() + timedelta(hours=self.schedule_delay_hours)
                
                # Create post record
                post = Post(
                    content_id=content_id,
                    platform=platform,
                    caption=script.caption if script else "",
                    hashtags=script.hashtags if script else [],
                    scheduled_at=post_time,
                    status="scheduled",
                    metadata={
                        "title": script.title if script else "",
                        "video_path": content.final_video_path
                    }
                )
                
                post_id = self.db.save_post(post)
                
                results.append(DistributionResult(
                    post_id=post_id,
                    platform=platform,
                    status="scheduled",
                    scheduled_at=post_time
                ))
                
                logger.info(f"Scheduled {platform} post for {post_time}: {post_id}")
                
            except Exception as e:
                logger.error(f"Error scheduling {platform} post: {e}")
                results.append(DistributionResult(
                    platform=platform,
                    status="failed",
                    error_message=str(e)
                ))
        
        return results
    
    def publish_scheduled(self, platform: str = None) -> List[DistributionResult]:
        """
        Publish all scheduled posts that are due.
        
        Args:
            platform: Filter by platform (publishes all if None)
        
        Returns:
            List of DistributionResult for published posts
        """
        
        results = []
        
        # Get scheduled posts that are due
        scheduled_posts = self.db.get_scheduled_posts(platform)
        
        logger.info(f"Found {len(scheduled_posts)} posts ready to publish")
        
        for post in scheduled_posts:
            try:
                result = self._publish_post(post)
                results.append(result)
                
            except Exception as e:
                logger.error(f"Error publishing post {post.id}: {e}")
                results.append(DistributionResult(
                    post_id=post.id,
                    platform=post.platform,
                    status="failed",
                    error_message=str(e)
                ))
                
                # Update retry count
                self.db.update_post(post.id, {
                    "retry_count": post.retry_count + 1,
                    "error_message": str(e)
                })
        
        return results
    
    def _publish_post(self, post: Post) -> DistributionResult:
        """Publish a single post to its platform"""
        
        result = DistributionResult(
            post_id=post.id,
            platform=post.platform,
            status="publishing"
        )
        
        # Get content
        content = self.db.get_content(post.content_id)
        if not content:
            result.status = "failed"
            result.error_message = "Content not found"
            return result
        
        video_path = content.final_video_path
        if not video_path or not os.path.exists(video_path):
            result.status = "failed"
            result.error_message = f"Video file not found: {video_path}"
            return result
        
        # Build caption with hashtags
        caption = post.caption
        if post.hashtags:
            caption += "\n\n" + " ".join(post.hashtags)
        
        # Publish based on method
        if self.ayrshare_api_key:
            # Use Ayrshare for multi-platform publishing
            publish_result = self._publish_via_ayrshare(
                video_path=video_path,
                caption=caption,
                platform=post.platform
            )
        elif post.platform == "facebook" and self.facebook_token:
            # Direct Facebook API
            publish_result = self._publish_to_facebook(
                video_path=video_path,
                caption=caption
            )
        elif post.platform == "tiktok" and self.tiktok_token:
            # Direct TikTok API
            publish_result = self._publish_to_tiktok(
                video_path=video_path,
                caption=caption
            )
        else:
            result.status = "failed"
            result.error_message = f"No API configured for {post.platform}"
            return result
        
        if publish_result["success"]:
            result.status = "published"
            result.post_url = publish_result.get("url", "")
            result.published_at = datetime.now()
            result.metadata = publish_result
            
            # Update database
            self.db.update_post(post.id, {
                "status": "published",
                "post_id": publish_result.get("post_id", ""),
                "post_url": publish_result.get("url", ""),
                "published_at": datetime.now()
            })
            
            logger.info(f"Published to {post.platform}: {result.post_url}")
        else:
            result.status = "failed"
            result.error_message = publish_result.get("error", "Unknown error")
            
            self.db.update_post(post.id, {
                "status": "failed",
                "error_message": result.error_message,
                "retry_count": post.retry_count + 1
            })
        
        return result
    
    def _publish_via_ayrshare(
        self,
        video_path: str,
        caption: str,
        platform: str
    ) -> Dict:
        """Publish using Ayrshare API (multi-platform)"""
        
        platform_map = {
            "facebook": "facebook",
            "tiktok": "tiktok",
            "youtube": "youtube",
            "instagram": "instagram"
        }
        
        ayrshare_platform = platform_map.get(platform)
        if not ayrshare_platform:
            return {"success": False, "error": f"Platform {platform} not supported by Ayrshare"}
        
        try:
            # First, upload video to get URL
            # (In production, you'd upload to a CDN or use Ayrshare's media upload)
            
            headers = {
                "Authorization": f"Bearer {self.ayrshare_api_key}",
                "Content-Type": "application/json"
            }
            
            # For now, assume video is accessible via URL
            # In production, upload to S3/CDN first
            payload = {
                "post": caption,
                "platforms": [ayrshare_platform],
                "mediaUrls": [],  # Would include video URL
                "shortenLinks": False,
                "isVideo": True
            }
            
            response = requests.post(
                "https://app.ayrshare.com/api/post",
                headers=headers,
                json=payload,
                timeout=120
            )
            
            if response.ok:
                data = response.json()
                return {
                    "success": True,
                    "post_id": data.get("id", ""),
                    "url": data.get("postUrl", ""),
                    "response": data
                }
            else:
                return {
                    "success": False,
                    "error": response.text
                }
                
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _publish_to_facebook(self, video_path: str, caption: str) -> Dict:
        """Publish directly to Facebook Reels"""
        
        try:
            # Facebook Reels API
            # Step 1: Initialize upload session
            init_url = "https://graph.facebook.com/v18.0/me/video_reels"
            
            with open(video_path, 'rb') as video_file:
                response = requests.post(
                    init_url,
                    params={"access_token": self.facebook_token},
                    files={"source": video_file},
                    data={"description": caption},
                    timeout=300
                )
            
            if response.ok:
                data = response.json()
                return {
                    "success": True,
                    "post_id": data.get("id", ""),
                    "url": f"https://www.facebook.com/reel/{data.get('id', '')}",
                    "response": data
                }
            else:
                return {
                    "success": False,
                    "error": response.text
                }
                
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _publish_to_tiktok(self, video_path: str, caption: str) -> Dict:
        """Publish directly to TikTok"""
        
        try:
            # TikTok Content Posting API
            # This requires TikTok for Business account
            
            # Step 1: Initialize upload
            init_url = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
            
            headers = {
                "Authorization": f"Bearer {self.tiktok_token}",
                "Content-Type": "application/json"
            }
            
            file_size = os.path.getsize(video_path)
            
            payload = {
                "post_info": {
                    "title": caption[:150],  # TikTok title limit
                    "privacy_level": "PUBLIC_TO_EVERYONE",
                    "disable_comment": False,
                    "disable_duet": False,
                    "disable_stitch": False
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": file_size
                }
            }
            
            response = requests.post(
                init_url,
                headers=headers,
                json=payload,
                timeout=60
            )
            
            if response.ok:
                init_data = response.json()
                upload_url = init_data.get("data", {}).get("upload_url")
                
                # Step 2: Upload video
                if upload_url:
                    with open(video_path, 'rb') as video_file:
                        upload_response = requests.put(
                            upload_url,
                            data=video_file,
                            headers={"Content-Type": "video/mp4"},
                            timeout=300
                        )
                    
                    if upload_response.ok:
                        publish_id = init_data.get("data", {}).get("publish_id")
                        return {
                            "success": True,
                            "post_id": publish_id,
                            "url": "",  # TikTok doesn't return URL immediately
                            "response": init_data
                        }
                
                return {"success": False, "error": "Upload failed"}
            else:
                return {"success": False, "error": response.text}
                
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    # ==========================================
    # ANALYTICS & FEEDBACK LOOP
    # ==========================================
    
    def fetch_analytics(
        self,
        post_id: str = None,
        platform: str = None,
        hours_back: int = 24
    ) -> List[AnalyticsSnapshot]:
        """
        Fetch analytics for published posts.
        
        Args:
            post_id: Specific post to fetch (fetches all if None)
            platform: Filter by platform
            hours_back: How far back to look for posts
        
        Returns:
            List of AnalyticsSnapshot
        """
        
        results = []
        
        # Get published posts
        # (In production, query for posts published in last N hours)
        
        if self.ayrshare_api_key:
            analytics_data = self._fetch_ayrshare_analytics(platform)
        elif platform == "facebook" and self.facebook_token:
            analytics_data = self._fetch_facebook_analytics()
        else:
            logger.warning("No analytics API configured")
            return results
        
        for item in analytics_data:
            snapshot = AnalyticsSnapshot(
                post_id=item.get("post_id", ""),
                platform=item.get("platform", platform or "unknown"),
                views=item.get("views", 0),
                likes=item.get("likes", 0),
                comments=item.get("comments", 0),
                shares=item.get("shares", 0),
                saves=item.get("saves", 0)
            )
            
            # Calculate engagement rate
            if snapshot.views > 0:
                engagement = snapshot.likes + snapshot.comments + snapshot.shares
                snapshot.engagement_rate = engagement / snapshot.views
            
            # Calculate virality score (simplified)
            snapshot.virality_score = self._calculate_virality_score(snapshot)
            
            results.append(snapshot)
            
            # Save to database
            self._save_analytics(snapshot)
        
        return results
    
    def _fetch_ayrshare_analytics(self, platform: str = None) -> List[Dict]:
        """Fetch analytics from Ayrshare"""
        
        try:
            headers = {
                "Authorization": f"Bearer {self.ayrshare_api_key}"
            }
            
            response = requests.get(
                "https://app.ayrshare.com/api/analytics/social",
                headers=headers,
                params={"platforms": platform} if platform else {},
                timeout=30
            )
            
            if response.ok:
                return response.json().get("analytics", [])
            
        except Exception as e:
            logger.error(f"Error fetching Ayrshare analytics: {e}")
        
        return []
    
    def _fetch_facebook_analytics(self) -> List[Dict]:
        """Fetch analytics from Facebook Graph API"""
        
        try:
            response = requests.get(
                "https://graph.facebook.com/v18.0/me/video_reels",
                params={
                    "access_token": self.facebook_token,
                    "fields": "id,views,likes.summary(true),comments.summary(true),shares"
                },
                timeout=30
            )
            
            if response.ok:
                data = response.json()
                return [
                    {
                        "post_id": item.get("id"),
                        "platform": "facebook",
                        "views": item.get("views", 0),
                        "likes": item.get("likes", {}).get("summary", {}).get("total_count", 0),
                        "comments": item.get("comments", {}).get("summary", {}).get("total_count", 0),
                        "shares": item.get("shares", {}).get("count", 0)
                    }
                    for item in data.get("data", [])
                ]
            
        except Exception as e:
            logger.error(f"Error fetching Facebook analytics: {e}")
        
        return []
    
    def _calculate_virality_score(self, snapshot: AnalyticsSnapshot) -> float:
        """
        Calculate a virality score based on engagement metrics.
        
        Score factors:
        - Engagement rate (likes + comments + shares / views)
        - Share ratio (shares are most valuable for virality)
        - Save ratio (saves indicate high-quality content)
        """
        
        if snapshot.views == 0:
            return 0.0
        
        # Base engagement score
        engagement_score = snapshot.engagement_rate * 100
        
        # Share bonus (shares are 3x more valuable)
        share_ratio = snapshot.shares / snapshot.views
        share_bonus = share_ratio * 300
        
        # Save bonus (saves indicate content people want to revisit)
        save_ratio = snapshot.saves / snapshot.views if snapshot.saves > 0 else 0
        save_bonus = save_ratio * 200
        
        # Total score (capped at 100)
        total = engagement_score + share_bonus + save_bonus
        return min(100.0, total)
    
    def _save_analytics(self, snapshot: AnalyticsSnapshot):
        """Save analytics snapshot to database"""
        
        analytics = Analytics(
            post_id=snapshot.post_id,
            views=snapshot.views,
            likes=snapshot.likes,
            comments=snapshot.comments,
            shares=snapshot.shares,
            saves=snapshot.saves,
            engagement_rate=snapshot.engagement_rate,
            virality_score=snapshot.virality_score,
            hours_since_post=snapshot.hours_since_post,
            raw_data={"snapshot": True}
        )
        
        try:
            self.db.save_analytics(analytics)
        except Exception as e:
            logger.error(f"Error saving analytics: {e}")
    
    def run_feedback_loop(self):
        """
        Run the AI learning feedback loop.
        
        This:
        1. Analyzes recent post performance
        2. Identifies patterns in successful content
        3. Updates AI learning insights
        4. Updates peak hours based on actual performance
        """
        
        logger.info("Running feedback loop...")
        
        # 1. Fetch latest analytics
        analytics = self.fetch_analytics(hours_back=48)
        
        if not analytics:
            logger.info("No new analytics to process")
            return
        
        # 2. Analyze performance patterns
        performance = self.db.analyze_content_performance()
        
        # 3. Save insights
        if performance.get("tone_performance"):
            best_tone = max(
                performance["tone_performance"],
                key=lambda x: x.get("avg_engagement", 0)
            )
            
            self.db.save_insight(
                insight_type="tone_performance",
                insight_data={
                    "best_tone": best_tone.get("tone"),
                    "avg_engagement": best_tone.get("avg_engagement"),
                    "sample_size": best_tone.get("total_posts")
                },
                recommendations=[
                    f"Prioritize '{best_tone.get('tone')}' tone for higher engagement"
                ],
                confidence=min(1.0, best_tone.get("total_posts", 0) / 20)
            )
        
        if performance.get("top_hashtags"):
            self.db.save_insight(
                insight_type="hashtag_effectiveness",
                insight_data={
                    "top_hashtags": [h["hashtag"] for h in performance["top_hashtags"][:10]]
                },
                recommendations=[
                    "Include these hashtags in future content"
                ],
                confidence=0.7
            )
        
        # 4. Update peak hours
        for platform in self.target_platforms:
            try:
                self.db.update_peak_hours_from_analytics(platform)
                logger.info(f"Updated peak hours for {platform}")
            except Exception as e:
                logger.error(f"Error updating peak hours for {platform}: {e}")
        
        logger.info("Feedback loop complete")
