"""
Phase 3: Validation & Quality Control
Validates content meets platform requirements and safety guidelines
"""

import os
import logging
import subprocess
import json
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from services.database import DatabaseService, Content

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of content validation"""
    content_id: str = ""
    passed: bool = False
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    # Technical checks
    duration_valid: bool = False
    resolution_valid: bool = False
    aspect_ratio_valid: bool = False
    file_size_valid: bool = False
    codec_valid: bool = False
    
    # Quality checks
    audio_levels_valid: bool = False
    video_quality_score: float = 0.0
    
    # Safety checks
    safety_score: float = 1.0  # 0.0 = unsafe, 1.0 = safe
    safety_flags: List[str] = field(default_factory=list)
    
    # Metadata
    actual_duration: float = 0.0
    actual_resolution: str = ""
    actual_file_size: int = 0
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class PlatformRequirements:
    """Platform-specific video requirements"""
    platform: str
    min_duration: float = 3.0
    max_duration: float = 60.0
    aspect_ratios: List[str] = field(default_factory=lambda: ["9:16"])
    min_resolution: Tuple[int, int] = (540, 960)
    max_resolution: Tuple[int, int] = (2160, 3840)
    max_file_size_mb: int = 500
    supported_codecs: List[str] = field(default_factory=lambda: ["h264", "hevc"])
    max_bitrate_mbps: float = 25.0


class ValidationPhase:
    """
    Phase 3: Validation & Quality Control
    
    This phase:
    1. Validates video meets platform technical requirements
    2. Checks audio levels and quality
    3. Runs safety/content moderation checks
    4. Ensures compliance with platform guidelines
    5. Marks content as ready or failed
    """
    
    # Platform requirements
    PLATFORM_REQUIREMENTS = {
        "facebook": PlatformRequirements(
            platform="facebook",
            min_duration=3.0,
            max_duration=90.0,  # Reels
            aspect_ratios=["9:16", "1:1", "4:5"],
            min_resolution=(540, 960),
            max_file_size_mb=1000,
            supported_codecs=["h264", "hevc"]
        ),
        "tiktok": PlatformRequirements(
            platform="tiktok",
            min_duration=3.0,
            max_duration=180.0,  # 3 minutes for some accounts
            aspect_ratios=["9:16"],
            min_resolution=(540, 960),
            max_file_size_mb=500,
            supported_codecs=["h264", "hevc"]
        ),
        "youtube": PlatformRequirements(
            platform="youtube",
            min_duration=0.0,  # Shorts can be very short
            max_duration=60.0,  # Shorts max
            aspect_ratios=["9:16"],
            min_resolution=(720, 1280),
            max_file_size_mb=256,
            supported_codecs=["h264", "hevc", "vp9"]
        ),
        "instagram": PlatformRequirements(
            platform="instagram",
            min_duration=3.0,
            max_duration=90.0,  # Reels
            aspect_ratios=["9:16", "1:1", "4:5"],
            min_resolution=(600, 1067),
            max_file_size_mb=650,
            supported_codecs=["h264", "hevc"]
        )
    }
    
    # Safety keywords to flag (basic implementation)
    SAFETY_KEYWORDS = [
        "violence", "hate", "harassment", "adult", "gambling",
        "drugs", "weapons", "dangerous", "misinformation"
    ]
    
    def __init__(
        self,
        db: DatabaseService,
        config: Dict
    ):
        self.db = db
        self.config = config
        
        self.target_platforms = config.get("platforms", ["facebook"])
        self.safety_threshold = config.get("safety_threshold", 0.8)
        self.auto_fix = config.get("auto_fix_issues", False)
    
    def run(self, content_ids: List[str]) -> List[ValidationResult]:
        """
        Validate multiple content items.
        
        Args:
            content_ids: List of content IDs to validate
        
        Returns:
            List of ValidationResult for each content
        """
        
        results = []
        
        for content_id in content_ids:
            logger.info(f"Validating content: {content_id}")
            
            try:
                result = self.validate_content(content_id)
                results.append(result)
                
            except Exception as e:
                logger.error(f"Validation error for {content_id}: {e}")
                results.append(ValidationResult(
                    content_id=content_id,
                    passed=False,
                    errors=[str(e)]
                ))
        
        return results
    
    def validate_content(
        self,
        content_id: str,
        platforms: List[str] = None
    ) -> ValidationResult:
        """
        Validate a single content item.
        
        Args:
            content_id: Content ID to validate
            platforms: Override platforms to validate against
        
        Returns:
            ValidationResult with all check results
        """
        
        result = ValidationResult(content_id=content_id)
        platforms = platforms or self.target_platforms
        
        # Get content from database
        content = self.db.get_content(content_id)
        if not content:
            result.errors.append(f"Content not found: {content_id}")
            return result
        
        video_path = content.final_video_path or content.video_local_path
        if not video_path or not os.path.exists(video_path):
            result.errors.append(f"Video file not found: {video_path}")
            return result
        
        logger.info(f"Validating video: {video_path}")
        
        # Step 1: Get video metadata
        metadata = self._get_video_metadata(video_path)
        if not metadata:
            result.errors.append("Could not read video metadata")
            return result
        
        result.actual_duration = metadata.get("duration", 0)
        result.actual_resolution = metadata.get("resolution", "")
        result.actual_file_size = metadata.get("file_size", 0)
        
        # Step 2: Validate against each platform
        all_checks_passed = True
        
        for platform in platforms:
            requirements = self.PLATFORM_REQUIREMENTS.get(platform)
            if not requirements:
                result.warnings.append(f"Unknown platform: {platform}")
                continue
            
            # Duration check
            duration_ok = self._check_duration(
                metadata["duration"],
                requirements.min_duration,
                requirements.max_duration
            )
            if not duration_ok:
                result.errors.append(
                    f"[{platform}] Duration {metadata['duration']:.1f}s outside range "
                    f"({requirements.min_duration}-{requirements.max_duration}s)"
                )
                all_checks_passed = False
            result.duration_valid = duration_ok
            
            # Resolution check
            resolution_ok = self._check_resolution(
                metadata.get("width", 0),
                metadata.get("height", 0),
                requirements.min_resolution,
                requirements.max_resolution
            )
            if not resolution_ok:
                result.errors.append(
                    f"[{platform}] Resolution {metadata.get('width')}x{metadata.get('height')} "
                    f"below minimum {requirements.min_resolution}"
                )
                all_checks_passed = False
            result.resolution_valid = resolution_ok
            
            # Aspect ratio check
            aspect_ok = self._check_aspect_ratio(
                metadata.get("width", 0),
                metadata.get("height", 0),
                requirements.aspect_ratios
            )
            if not aspect_ok:
                calculated_ratio = self._calculate_aspect_ratio(
                    metadata.get("width", 0),
                    metadata.get("height", 0)
                )
                result.warnings.append(
                    f"[{platform}] Aspect ratio {calculated_ratio} not in recommended: "
                    f"{requirements.aspect_ratios}"
                )
            result.aspect_ratio_valid = aspect_ok
            
            # File size check
            file_size_mb = metadata.get("file_size", 0) / (1024 * 1024)
            file_size_ok = file_size_mb <= requirements.max_file_size_mb
            if not file_size_ok:
                result.errors.append(
                    f"[{platform}] File size {file_size_mb:.1f}MB exceeds max {requirements.max_file_size_mb}MB"
                )
                all_checks_passed = False
            result.file_size_valid = file_size_ok
            
            # Codec check
            codec = metadata.get("codec", "").lower()
            codec_ok = any(c in codec for c in requirements.supported_codecs)
            if not codec_ok:
                result.warnings.append(
                    f"[{platform}] Codec {codec} may not be optimal, recommended: {requirements.supported_codecs}"
                )
            result.codec_valid = codec_ok
        
        # Step 3: Audio level check
        audio_ok = self._check_audio_levels(video_path)
        if not audio_ok:
            result.warnings.append("Audio levels may be suboptimal")
        result.audio_levels_valid = audio_ok
        
        # Step 4: Safety check (basic implementation)
        safety_result = self._check_safety(content)
        result.safety_score = safety_result["score"]
        result.safety_flags = safety_result["flags"]
        
        if result.safety_score < self.safety_threshold:
            result.errors.append(
                f"Safety score {result.safety_score:.2f} below threshold {self.safety_threshold}"
            )
            all_checks_passed = False
        
        # Final result
        result.passed = all_checks_passed and len(result.errors) == 0
        
        # Update database
        self.db.update_content(content_id, {
            "validation_passed": result.passed,
            "validation_errors": result.errors + result.warnings,
            "safety_score": result.safety_score,
            "status": "ready" if result.passed else "failed"
        })
        
        logger.info(f"Validation {'PASSED' if result.passed else 'FAILED'} for {content_id}")
        
        return result
    
    def _get_video_metadata(self, video_path: str) -> Optional[Dict]:
        """Get video metadata using FFprobe"""
        
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-print_format", "json",
                "-show_format", "-show_streams",
                video_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            data = json.loads(result.stdout)
            
            # Extract video stream info
            video_stream = None
            audio_stream = None
            
            for stream in data.get("streams", []):
                if stream.get("codec_type") == "video" and not video_stream:
                    video_stream = stream
                elif stream.get("codec_type") == "audio" and not audio_stream:
                    audio_stream = stream
            
            format_info = data.get("format", {})
            
            return {
                "duration": float(format_info.get("duration", 0)),
                "file_size": int(format_info.get("size", 0)),
                "bitrate": int(format_info.get("bit_rate", 0)),
                "width": int(video_stream.get("width", 0)) if video_stream else 0,
                "height": int(video_stream.get("height", 0)) if video_stream else 0,
                "codec": video_stream.get("codec_name", "") if video_stream else "",
                "fps": self._parse_fps(video_stream.get("r_frame_rate", "0/1")) if video_stream else 0,
                "has_audio": audio_stream is not None,
                "audio_codec": audio_stream.get("codec_name", "") if audio_stream else ""
            }
            
        except Exception as e:
            logger.error(f"Error getting video metadata: {e}")
            
            # Fallback: get basic info from file
            try:
                file_size = os.path.getsize(video_path)
                return {
                    "duration": 0,
                    "file_size": file_size,
                    "width": 0,
                    "height": 0,
                    "codec": ""
                }
            except:
                return None
    
    def _parse_fps(self, fps_str: str) -> float:
        """Parse FPS from FFprobe format (e.g., '30/1')"""
        try:
            num, den = fps_str.split("/")
            return float(num) / float(den)
        except:
            return 0.0
    
    def _check_duration(
        self,
        duration: float,
        min_duration: float,
        max_duration: float
    ) -> bool:
        """Check if duration is within acceptable range"""
        return min_duration <= duration <= max_duration
    
    def _check_resolution(
        self,
        width: int,
        height: int,
        min_res: Tuple[int, int],
        max_res: Tuple[int, int]
    ) -> bool:
        """Check if resolution meets requirements"""
        # For vertical video, height > width
        min_w, min_h = min_res
        max_w, max_h = max_res
        
        # Check minimum
        if width < min_w or height < min_h:
            return False
        
        # Check maximum (if specified)
        if max_w > 0 and max_h > 0:
            if width > max_w or height > max_h:
                return False
        
        return True
    
    def _check_aspect_ratio(
        self,
        width: int,
        height: int,
        allowed_ratios: List[str]
    ) -> bool:
        """Check if aspect ratio is acceptable"""
        if width == 0 or height == 0:
            return False
        
        ratio = self._calculate_aspect_ratio(width, height)
        
        return ratio in allowed_ratios
    
    def _calculate_aspect_ratio(self, width: int, height: int) -> str:
        """Calculate aspect ratio string"""
        if width == 0 or height == 0:
            return "0:0"
        
        from math import gcd
        divisor = gcd(width, height)
        w = width // divisor
        h = height // divisor
        
        # Normalize common ratios
        common_ratios = {
            (9, 16): "9:16",
            (16, 9): "16:9",
            (1, 1): "1:1",
            (4, 5): "4:5",
            (3, 4): "3:4"
        }
        
        return common_ratios.get((w, h), f"{w}:{h}")
    
    def _check_audio_levels(self, video_path: str) -> bool:
        """Check audio levels are appropriate"""
        
        try:
            cmd = [
                "ffmpeg", "-i", video_path,
                "-af", "volumedetect",
                "-f", "null", "-"
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            output = result.stderr
            
            # Parse max volume
            for line in output.split("\n"):
                if "max_volume" in line:
                    # Extract dB value
                    import re
                    match = re.search(r"max_volume:\s*([-\d.]+)\s*dB", line)
                    if match:
                        max_vol = float(match.group(1))
                        # Should be between -20dB and 0dB for good levels
                        return -20 <= max_vol <= 0
            
            return True  # Default to OK if we can't determine
            
        except Exception as e:
            logger.warning(f"Could not check audio levels: {e}")
            return True
    
    def _check_safety(self, content: Content) -> Dict:
        """
        Basic safety/content moderation check.
        
        In production, this would use:
        - AI Vision API for visual content analysis
        - NLP for text content analysis
        - Third-party moderation services
        """
        
        flags = []
        score = 1.0
        
        # Check metadata for flags
        if content.metadata:
            title = str(content.metadata.get("title", "")).lower()
            
            for keyword in self.SAFETY_KEYWORDS:
                if keyword in title:
                    flags.append(f"Title contains flagged keyword: {keyword}")
                    score -= 0.2
        
        # Get script content if available
        if content.script_id:
            script = self.db.get_script(content.script_id)
            if script:
                script_text = script.script_text.lower()
                caption = (script.caption or "").lower()
                
                for keyword in self.SAFETY_KEYWORDS:
                    if keyword in script_text or keyword in caption:
                        flags.append(f"Content contains flagged keyword: {keyword}")
                        score -= 0.15
        
        # Ensure score stays in valid range
        score = max(0.0, min(1.0, score))
        
        return {
            "score": score,
            "flags": flags,
            "checked_at": datetime.now().isoformat()
        }
    
    def quick_validate(self, video_path: str, platform: str = "facebook") -> Dict:
        """
        Quick validation without database interaction.
        Useful for testing.
        """
        
        metadata = self._get_video_metadata(video_path)
        if not metadata:
            return {"valid": False, "error": "Could not read video"}
        
        requirements = self.PLATFORM_REQUIREMENTS.get(platform)
        if not requirements:
            return {"valid": False, "error": f"Unknown platform: {platform}"}
        
        errors = []
        
        # Duration
        if not self._check_duration(metadata["duration"], requirements.min_duration, requirements.max_duration):
            errors.append(f"Duration {metadata['duration']:.1f}s not valid")
        
        # Resolution
        if not self._check_resolution(metadata["width"], metadata["height"], requirements.min_resolution, requirements.max_resolution):
            errors.append(f"Resolution {metadata['width']}x{metadata['height']} not valid")
        
        # File size
        file_size_mb = metadata["file_size"] / (1024 * 1024)
        if file_size_mb > requirements.max_file_size_mb:
            errors.append(f"File size {file_size_mb:.1f}MB exceeds max")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "metadata": metadata
        }
