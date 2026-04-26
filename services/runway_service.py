"""
RunwayML Service for FB Viral Automator
Handles AI video generation via RunwayML Gen-3 Alpha API
"""

import os
import time
import logging
import requests
from typing import Optional, Dict, Any
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class VideoGenerationResult:
    """Container for video generation result"""
    task_id: str
    status: str  # 'pending', 'processing', 'completed', 'failed'
    video_url: Optional[str] = None
    local_path: Optional[str] = None
    duration_sec: float = 0.0
    error_message: Optional[str] = None
    metadata: Dict = None


class RunwayService:
    """
    RunwayML API service for generating AI videos.
    Uses Gen-3 Alpha for high-quality video generation.
    """
    
    BASE_URL = "https://api.runwayml.com/v1"
    
    # Gen-3 Alpha supports these durations
    SUPPORTED_DURATIONS = [5, 10]  # seconds
    
    # Aspect ratios
    ASPECT_RATIOS = {
        "9:16": "portrait",   # TikTok, Reels, Shorts
        "16:9": "landscape",  # YouTube
        "1:1": "square"       # Instagram Feed
    }
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("RUNWAYML_API_KEY")
        if not self.api_key:
            raise ValueError("RUNWAYML_API_KEY environment variable is required")
        
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Runway-Version": "2024-11-06"
        }
        
        self.output_dir = Path("generated_videos")
        self.output_dir.mkdir(exist_ok=True)
    
    def generate_video(
        self,
        prompt: str,
        duration: int = 5,
        aspect_ratio: str = "9:16",
        seed: Optional[int] = None,
        image_url: Optional[str] = None,
        style: str = "cinematic"
    ) -> VideoGenerationResult:
        """
        Generate a video using RunwayML Gen-3 Alpha.
        
        Args:
            prompt: Text description of the video to generate
            duration: Video duration in seconds (5 or 10)
            aspect_ratio: Aspect ratio (9:16, 16:9, or 1:1)
            seed: Random seed for reproducibility
            image_url: Optional starting image URL for image-to-video
            style: Visual style hint (cinematic, artistic, realistic)
        
        Returns:
            VideoGenerationResult with task info and status
        """
        
        # Validate duration
        if duration not in self.SUPPORTED_DURATIONS:
            logger.warning(f"Duration {duration}s not supported, using 5s")
            duration = 5
        
        # Enhance prompt with style hints
        enhanced_prompt = self._enhance_prompt(prompt, style, aspect_ratio)
        
        # Build request payload
        payload = {
            "promptText": enhanced_prompt,
            "model": "gen3a_turbo",
            "duration": duration,
            "ratio": self.ASPECT_RATIOS.get(aspect_ratio, "portrait"),
            "watermark": False
        }
        
        if seed is not None:
            payload["seed"] = seed
        
        if image_url:
            payload["promptImage"] = image_url
        
        try:
            # Submit generation task
            response = requests.post(
                f"{self.BASE_URL}/image_to_video" if image_url else f"{self.BASE_URL}/text_to_video",
                headers=self.headers,
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            
            result = response.json()
            task_id = result.get("id")
            
            logger.info(f"Video generation started: {task_id}")
            
            return VideoGenerationResult(
                task_id=task_id,
                status="processing",
                metadata={
                    "prompt": prompt,
                    "duration": duration,
                    "aspect_ratio": aspect_ratio,
                    "style": style
                }
            )
            
        except requests.exceptions.RequestException as e:
            logger.error(f"RunwayML API error: {e}")
            return VideoGenerationResult(
                task_id="",
                status="failed",
                error_message=str(e)
            )
    
    def check_status(self, task_id: str) -> VideoGenerationResult:
        """Check the status of a video generation task"""
        
        try:
            response = requests.get(
                f"{self.BASE_URL}/tasks/{task_id}",
                headers=self.headers,
                timeout=30
            )
            response.raise_for_status()
            
            result = response.json()
            status = result.get("status", "unknown")
            
            video_result = VideoGenerationResult(
                task_id=task_id,
                status=self._map_status(status),
                metadata=result
            )
            
            if status == "SUCCEEDED":
                video_result.video_url = result.get("output", [None])[0]
                video_result.duration_sec = result.get("duration", 0)
            elif status == "FAILED":
                video_result.error_message = result.get("failure", "Unknown error")
            
            return video_result
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error checking task status: {e}")
            return VideoGenerationResult(
                task_id=task_id,
                status="failed",
                error_message=str(e)
            )
    
    def wait_for_completion(
        self,
        task_id: str,
        timeout: int = 300,
        poll_interval: int = 10
    ) -> VideoGenerationResult:
        """
        Wait for video generation to complete.
        
        Args:
            task_id: The task ID to wait for
            timeout: Maximum wait time in seconds
            poll_interval: Time between status checks
        
        Returns:
            Final VideoGenerationResult
        """
        
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            result = self.check_status(task_id)
            
            if result.status == "completed":
                logger.info(f"Video generation completed: {task_id}")
                return result
            elif result.status == "failed":
                logger.error(f"Video generation failed: {result.error_message}")
                return result
            
            logger.info(f"Video generation in progress... ({int(time.time() - start_time)}s)")
            time.sleep(poll_interval)
        
        return VideoGenerationResult(
            task_id=task_id,
            status="failed",
            error_message=f"Timeout after {timeout} seconds"
        )
    
    def download_video(
        self,
        video_url: str,
        filename: Optional[str] = None
    ) -> str:
        """
        Download generated video to local storage.
        
        Args:
            video_url: URL of the generated video
            filename: Optional filename (will generate if not provided)
        
        Returns:
            Local file path of downloaded video
        """
        
        if not filename:
            filename = f"runway_{int(time.time())}.mp4"
        
        local_path = self.output_dir / filename
        
        try:
            response = requests.get(video_url, stream=True, timeout=120)
            response.raise_for_status()
            
            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            logger.info(f"Video downloaded: {local_path}")
            return str(local_path)
            
        except Exception as e:
            logger.error(f"Error downloading video: {e}")
            raise
    
    def generate_and_download(
        self,
        prompt: str,
        duration: int = 5,
        aspect_ratio: str = "9:16",
        style: str = "cinematic",
        image_url: Optional[str] = None,
        timeout: int = 300
    ) -> VideoGenerationResult:
        """
        Generate a video and download it in one call.
        
        This is a convenience method that handles the full workflow:
        1. Submit generation task
        2. Wait for completion
        3. Download the video
        
        Returns:
            VideoGenerationResult with local_path set
        """
        
        # Start generation
        result = self.generate_video(
            prompt=prompt,
            duration=duration,
            aspect_ratio=aspect_ratio,
            style=style,
            image_url=image_url
        )
        
        if result.status == "failed":
            return result
        
        # Wait for completion
        result = self.wait_for_completion(result.task_id, timeout=timeout)
        
        if result.status != "completed" or not result.video_url:
            return result
        
        # Download video
        try:
            filename = f"runway_{result.task_id[:8]}_{int(time.time())}.mp4"
            result.local_path = self.download_video(result.video_url, filename)
        except Exception as e:
            result.error_message = f"Download failed: {e}"
        
        return result
    
    def _enhance_prompt(self, prompt: str, style: str, aspect_ratio: str) -> str:
        """Enhance the prompt with style and technical hints"""
        
        style_hints = {
            "cinematic": "cinematic quality, professional lighting, smooth camera movement, high production value",
            "artistic": "artistic style, creative visuals, unique aesthetics, visually striking",
            "realistic": "photorealistic, natural lighting, authentic movement, lifelike details",
            "dynamic": "dynamic camera angles, energetic motion, engaging visuals, fast-paced",
            "minimal": "clean aesthetic, minimalist design, focused composition, elegant simplicity"
        }
        
        orientation_hints = {
            "9:16": "vertical composition, mobile-optimized framing, centered subject",
            "16:9": "wide cinematic framing, landscape composition",
            "1:1": "square composition, balanced framing"
        }
        
        style_hint = style_hints.get(style, style_hints["cinematic"])
        orientation_hint = orientation_hints.get(aspect_ratio, orientation_hints["9:16"])
        
        enhanced = f"{prompt}. {style_hint}, {orientation_hint}"
        
        return enhanced[:500]  # API limit
    
    def _map_status(self, api_status: str) -> str:
        """Map RunwayML API status to our internal status"""
        status_map = {
            "PENDING": "pending",
            "RUNNING": "processing",
            "SUCCEEDED": "completed",
            "FAILED": "failed",
            "CANCELLED": "failed"
        }
        return status_map.get(api_status, "processing")
    
    def get_account_info(self) -> Dict:
        """Get account information including credits"""
        try:
            response = requests.get(
                f"{self.BASE_URL}/account",
                headers=self.headers,
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return {}
    
    def estimate_cost(self, duration: int, num_videos: int = 1) -> Dict:
        """Estimate the cost of video generation"""
        # Gen-3 Alpha Turbo pricing (approximate)
        cost_per_second = 0.05  # $0.05 per second
        
        total_seconds = duration * num_videos
        total_cost = total_seconds * cost_per_second
        
        return {
            "duration_per_video": duration,
            "num_videos": num_videos,
            "total_seconds": total_seconds,
            "estimated_cost_usd": round(total_cost, 2),
            "cost_per_second": cost_per_second
        }


class MockRunwayService(RunwayService):
    """
    Mock service for testing without API calls.
    Returns simulated results for development.
    """
    
    def __init__(self, *args, **kwargs):
        self.output_dir = Path("generated_videos")
        self.output_dir.mkdir(exist_ok=True)
        self.api_key = "mock_key"
        self.headers = {}
    
    def generate_video(self, prompt: str, **kwargs) -> VideoGenerationResult:
        import uuid
        task_id = str(uuid.uuid4())
        
        logger.info(f"[MOCK] Video generation started: {task_id}")
        
        return VideoGenerationResult(
            task_id=task_id,
            status="processing",
            metadata={
                "prompt": prompt,
                "mock": True,
                **kwargs
            }
        )
    
    def check_status(self, task_id: str) -> VideoGenerationResult:
        # Always return completed for mock
        return VideoGenerationResult(
            task_id=task_id,
            status="completed",
            video_url="https://example.com/mock_video.mp4",
            duration_sec=5.0,
            metadata={"mock": True}
        )
    
    def download_video(self, video_url: str, filename: str = None) -> str:
        # Create an empty placeholder file
        if not filename:
            filename = f"mock_{int(time.time())}.mp4"
        
        local_path = self.output_dir / filename
        local_path.touch()
        
        logger.info(f"[MOCK] Video downloaded: {local_path}")
        return str(local_path)
