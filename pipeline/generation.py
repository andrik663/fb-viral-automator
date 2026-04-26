"""
Phase 2: Autonomous Content Generation
Generates videos with AI, adds TTS narration, and composes final content
"""

import os
import logging
import subprocess
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from services.database import DatabaseService, Content, AIScript
from services.runway_service import RunwayService, VideoGenerationResult
from services.elevenlabs_service import ElevenLabsService, AudioResult
from services.groq_service import GroqService

logger = logging.getLogger(__name__)


@dataclass
class GenerationResult:
    """Result of the generation phase"""
    content_id: str = ""
    status: str = "pending"  # pending, completed, failed
    video_path: str = ""
    audio_path: str = ""
    final_path: str = ""
    duration_sec: float = 0.0
    errors: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


class GenerationPhase:
    """
    Phase 2: Autonomous Content Generation
    
    This phase:
    1. Takes scripts from Phase 1
    2. Generates AI video using RunwayML
    3. Generates TTS narration using ElevenLabs
    4. Composes final video with audio overlay
    5. Adds auto-captions for accessibility
    """
    
    def __init__(
        self,
        db: DatabaseService,
        runway: RunwayService,
        elevenlabs: ElevenLabsService,
        groq: GroqService,
        config: Dict
    ):
        self.db = db
        self.runway = runway
        self.elevenlabs = elevenlabs
        self.groq = groq
        self.config = config
        
        # Output directories
        self.output_dir = Path(config.get("output_dir", "generated_content"))
        self.output_dir.mkdir(exist_ok=True)
        
        self.video_dir = self.output_dir / "videos"
        self.audio_dir = self.output_dir / "audio"
        self.final_dir = self.output_dir / "final"
        
        for dir in [self.video_dir, self.audio_dir, self.final_dir]:
            dir.mkdir(exist_ok=True)
        
        # Config
        self.video_duration = config.get("video_duration_sec", 5)
        self.aspect_ratio = config.get("aspect_ratio", "9:16")
        self.video_style = config.get("video_style", "cinematic")
        self.add_captions = config.get("add_captions", True)
    
    def run(self, script_ids: List[str]) -> List[GenerationResult]:
        """
        Generate content for multiple scripts.
        
        Args:
            script_ids: List of script IDs from Phase 1
        
        Returns:
            List of GenerationResult for each script
        """
        
        results = []
        
        for script_id in script_ids:
            logger.info(f"Processing script: {script_id}")
            
            try:
                result = self.generate_content(script_id)
                results.append(result)
                
            except Exception as e:
                logger.error(f"Error generating content for {script_id}: {e}")
                results.append(GenerationResult(
                    status="failed",
                    errors=[str(e)]
                ))
        
        return results
    
    def generate_content(self, script_id: str) -> GenerationResult:
        """
        Generate complete content for a single script.
        
        This includes:
        1. Video generation from prompt
        2. TTS audio generation
        3. Video composition with audio
        4. Caption overlay (optional)
        """
        
        result = GenerationResult()
        
        # Get script from database
        script = self.db.get_script(script_id)
        if not script:
            result.status = "failed"
            result.errors.append(f"Script not found: {script_id}")
            return result
        
        logger.info(f"Generating content for: {script.title[:50]}...")
        
        # Create content record
        content = Content(
            script_id=script_id,
            status="generating",
            video_prompt=script.generation_params.get("video_prompt", "") if script.generation_params else "",
            resolution="1080x1920" if self.aspect_ratio == "9:16" else "1920x1080",
            metadata={
                "title": script.title,
                "tone": script.tone
            }
        )
        content_id = self.db.save_content(content)
        result.content_id = content_id
        
        try:
            # Step 1: Generate video
            logger.info("Step 1: Generating AI video...")
            video_result = self._generate_video(script)
            
            if video_result.status != "completed":
                raise Exception(f"Video generation failed: {video_result.error_message}")
            
            result.video_path = video_result.local_path
            
            # Update content record
            self.db.update_content(content_id, {
                "video_url": video_result.video_url,
                "video_local_path": video_result.local_path,
                "status": "processing"
            })
            
            # Step 2: Generate TTS audio
            logger.info("Step 2: Generating TTS narration...")
            audio_result = self._generate_audio(script)
            
            if audio_result.status != "completed":
                raise Exception(f"Audio generation failed: {audio_result.error_message}")
            
            result.audio_path = audio_result.local_path
            
            # Update content record
            self.db.update_content(content_id, {
                "audio_local_path": audio_result.local_path
            })
            
            # Step 3: Compose final video
            logger.info("Step 3: Composing final video...")
            final_path = self._compose_video(
                video_path=video_result.local_path,
                audio_path=audio_result.local_path,
                script=script,
                content_id=content_id
            )
            
            result.final_path = final_path
            
            # Step 4: Get video metadata
            duration = self._get_video_duration(final_path)
            file_size = os.path.getsize(final_path) if os.path.exists(final_path) else 0
            
            result.duration_sec = duration
            result.status = "completed"
            
            # Update content record
            self.db.update_content(content_id, {
                "final_video_path": final_path,
                "duration_sec": duration,
                "file_size_bytes": file_size,
                "status": "ready"
            })
            
            logger.info(f"Content generation complete: {final_path}")
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Content generation failed: {error_msg}")
            
            result.status = "failed"
            result.errors.append(error_msg)
            
            self.db.update_content(content_id, {
                "status": "failed",
                "validation_errors": [error_msg]
            })
        
        return result
    
    def _generate_video(self, script: AIScript) -> VideoGenerationResult:
        """Generate AI video using RunwayML"""
        
        # Get or generate video prompt
        video_prompt = ""
        if script.generation_params:
            video_prompt = script.generation_params.get("video_prompt", "")
        
        if not video_prompt:
            # Generate prompt from script
            video_prompt = self.groq.generate_video_prompt(
                script=script.script_text,
                style=self.video_style,
                aspect_ratio=self.aspect_ratio
            )
        
        # Generate video
        result = self.runway.generate_and_download(
            prompt=video_prompt,
            duration=min(self.video_duration, 10),  # RunwayML max is 10s
            aspect_ratio=self.aspect_ratio,
            style=self.video_style,
            timeout=300
        )
        
        return result
    
    def _generate_audio(self, script: AIScript) -> AudioResult:
        """Generate TTS narration using ElevenLabs"""
        
        # Select appropriate voice based on tone
        voice_id = self.elevenlabs.get_voice_for_content(
            tone=script.tone,
            target_audience=script.generation_params.get("target_audience", "general") if script.generation_params else "general"
        )
        
        # Generate speech
        result = self.elevenlabs.generate_speech(
            text=script.script_text,
            voice_id=voice_id,
            voice_type=script.tone
        )
        
        return result
    
    def _compose_video(
        self,
        video_path: str,
        audio_path: str,
        script: AIScript,
        content_id: str
    ) -> str:
        """Compose final video with audio overlay and captions"""
        
        output_filename = f"viral_{content_id[:8]}_{int(datetime.now().timestamp())}.mp4"
        output_path = str(self.final_dir / output_filename)
        
        try:
            # Check if FFmpeg is available
            if not self._check_ffmpeg():
                logger.warning("FFmpeg not available, copying video without audio merge")
                # Just copy video as-is
                import shutil
                shutil.copy(video_path, output_path)
                return output_path
            
            # Build FFmpeg command
            if self.add_captions:
                # Generate SRT file for captions
                srt_path = self._generate_captions_srt(script, audio_path)
                
                # Compose with captions
                cmd = [
                    "ffmpeg", "-y",
                    "-i", video_path,
                    "-i", audio_path,
                    "-vf", f"subtitles={srt_path}:force_style='FontSize=24,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,Outline=2,MarginV=50'",
                    "-c:v", "libx264",
                    "-c:a", "aac",
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-shortest",
                    output_path
                ]
            else:
                # Compose without captions
                cmd = [
                    "ffmpeg", "-y",
                    "-i", video_path,
                    "-i", audio_path,
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-shortest",
                    output_path
                ]
            
            # Run FFmpeg
            subprocess.run(cmd, check=True, capture_output=True)
            
            logger.info(f"Video composed successfully: {output_path}")
            return output_path
            
        except subprocess.CalledProcessError as e:
            logger.error(f"FFmpeg error: {e.stderr.decode() if e.stderr else str(e)}")
            # Fallback: copy video without audio merge
            import shutil
            shutil.copy(video_path, output_path)
            return output_path
        
        except Exception as e:
            logger.error(f"Video composition error: {e}")
            raise
    
    def _generate_captions_srt(self, script: AIScript, audio_path: str) -> str:
        """Generate SRT subtitle file for captions"""
        
        # Simple word-by-word caption generation
        # In production, use ElevenLabs timestamps for precise sync
        
        words = script.script_text.split()
        duration_per_word = script.target_duration_sec / len(words) if words else 0.5
        
        srt_lines = []
        current_time = 0.0
        
        # Group words into caption chunks (3-5 words each)
        chunk_size = 4
        for i in range(0, len(words), chunk_size):
            chunk = words[i:i + chunk_size]
            chunk_text = " ".join(chunk)
            
            start_time = current_time
            end_time = current_time + (len(chunk) * duration_per_word)
            
            srt_lines.append(str(len(srt_lines) + 1))
            srt_lines.append(f"{self._format_srt_time(start_time)} --> {self._format_srt_time(end_time)}")
            srt_lines.append(chunk_text)
            srt_lines.append("")
            
            current_time = end_time
        
        # Write SRT file
        srt_path = str(self.output_dir / f"captions_{int(datetime.now().timestamp())}.srt")
        with open(srt_path, 'w') as f:
            f.write("\n".join(srt_lines))
        
        return srt_path
    
    def _format_srt_time(self, seconds: float) -> str:
        """Format seconds as SRT timestamp (HH:MM:SS,mmm)"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
    
    def _get_video_duration(self, video_path: str) -> float:
        """Get video duration in seconds using FFprobe"""
        
        try:
            cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                video_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(result.stdout.strip())
            
        except Exception as e:
            logger.warning(f"Could not get video duration: {e}")
            return 0.0
    
    def _check_ffmpeg(self) -> bool:
        """Check if FFmpeg is available"""
        try:
            subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
            return True
        except Exception:
            return False
    
    def generate_from_prompt(
        self,
        prompt: str,
        narration: str = None,
        duration: int = 5
    ) -> GenerationResult:
        """
        Quick method to generate content from a direct prompt.
        Bypasses the script system for testing.
        """
        
        result = GenerationResult()
        
        # Generate video
        video_result = self.runway.generate_and_download(
            prompt=prompt,
            duration=duration,
            aspect_ratio=self.aspect_ratio,
            style=self.video_style
        )
        
        if video_result.status != "completed":
            result.status = "failed"
            result.errors.append(f"Video generation failed: {video_result.error_message}")
            return result
        
        result.video_path = video_result.local_path
        
        # Generate audio if narration provided
        if narration:
            audio_result = self.elevenlabs.generate_speech(
                text=narration,
                voice_type="engaging"
            )
            
            if audio_result.status == "completed":
                result.audio_path = audio_result.local_path
        
        result.status = "completed"
        return result
