"""
ElevenLabs Service for FB Viral Automator
Handles text-to-speech audio generation for video narration
"""

import os
import time
import logging
import requests
from typing import Optional, Dict, List
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Voice:
    """Container for voice information"""
    voice_id: str
    name: str
    category: str  # 'premade', 'cloned', 'generated'
    labels: Dict = None
    preview_url: str = ""


@dataclass
class AudioResult:
    """Container for generated audio result"""
    status: str  # 'completed', 'failed'
    audio_url: Optional[str] = None
    local_path: Optional[str] = None
    duration_sec: float = 0.0
    character_count: int = 0
    voice_id: str = ""
    error_message: Optional[str] = None


class ElevenLabsService:
    """
    ElevenLabs API service for text-to-speech generation.
    Creates high-quality voice narration for videos.
    """
    
    BASE_URL = "https://api.elevenlabs.io/v1"
    
    # Popular pre-made voices optimized for different content types
    RECOMMENDED_VOICES = {
        "engaging": "21m00Tcm4TlvDq8ikWAM",   # Rachel - warm, engaging
        "professional": "AZnzlk1XvdvUeBnXmlld", # Domi - professional
        "energetic": "ErXwobaYiN019PkySvjV",   # Antoni - energetic
        "storytelling": "VR6AewLTigWG4xSOukaG", # Arnold - deep storytelling
        "friendly": "EXAVITQu4vr4xnSDxMaL",    # Bella - friendly, casual
        "authoritative": "onwK4e9ZLuTAKqWW03F9"  # Daniel - authoritative
    }
    
    # Voice settings presets
    VOICE_PRESETS = {
        "engaging": {
            "stability": 0.5,
            "similarity_boost": 0.75,
            "style": 0.5,
            "use_speaker_boost": True
        },
        "calm": {
            "stability": 0.8,
            "similarity_boost": 0.5,
            "style": 0.2,
            "use_speaker_boost": False
        },
        "energetic": {
            "stability": 0.3,
            "similarity_boost": 0.8,
            "style": 0.8,
            "use_speaker_boost": True
        },
        "professional": {
            "stability": 0.7,
            "similarity_boost": 0.6,
            "style": 0.3,
            "use_speaker_boost": True
        }
    }
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ELEVENLABS_API_KEY")
        if not self.api_key:
            raise ValueError("ELEVENLABS_API_KEY environment variable is required")
        
        self.headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json"
        }
        
        self.output_dir = Path("generated_audio")
        self.output_dir.mkdir(exist_ok=True)
    
    def generate_speech(
        self,
        text: str,
        voice_id: Optional[str] = None,
        voice_type: str = "engaging",
        model_id: str = "eleven_multilingual_v2",
        output_format: str = "mp3_44100_128"
    ) -> AudioResult:
        """
        Generate speech from text.
        
        Args:
            text: Text to convert to speech
            voice_id: Specific voice ID (overrides voice_type)
            voice_type: Type of voice preset (engaging, calm, energetic, professional)
            model_id: ElevenLabs model to use
            output_format: Audio output format
        
        Returns:
            AudioResult with generated audio
        """
        
        # Select voice
        if not voice_id:
            voice_id = self.RECOMMENDED_VOICES.get(voice_type, self.RECOMMENDED_VOICES["engaging"])
        
        # Get voice settings
        voice_settings = self.VOICE_PRESETS.get(voice_type, self.VOICE_PRESETS["engaging"])
        
        payload = {
            "text": text,
            "model_id": model_id,
            "voice_settings": voice_settings
        }
        
        try:
            response = requests.post(
                f"{self.BASE_URL}/text-to-speech/{voice_id}",
                headers=self.headers,
                json=payload,
                timeout=120
            )
            response.raise_for_status()
            
            # Save audio to file
            filename = f"tts_{voice_id[:8]}_{int(time.time())}.mp3"
            local_path = self.output_dir / filename
            
            with open(local_path, 'wb') as f:
                f.write(response.content)
            
            # Estimate duration (rough estimate based on character count)
            # Average speaking rate is about 150 words per minute
            # Average word is about 5 characters
            estimated_duration = (len(text) / 5) / 150 * 60
            
            logger.info(f"Speech generated: {local_path}")
            
            return AudioResult(
                status="completed",
                local_path=str(local_path),
                duration_sec=estimated_duration,
                character_count=len(text),
                voice_id=voice_id
            )
            
        except requests.exceptions.RequestException as e:
            logger.error(f"ElevenLabs API error: {e}")
            return AudioResult(
                status="failed",
                error_message=str(e),
                voice_id=voice_id
            )
    
    def generate_with_timestamps(
        self,
        text: str,
        voice_id: Optional[str] = None,
        voice_type: str = "engaging"
    ) -> Dict:
        """
        Generate speech with word-level timestamps.
        Useful for auto-captions synchronization.
        
        Returns:
            Dictionary with audio_path and word timestamps
        """
        
        if not voice_id:
            voice_id = self.RECOMMENDED_VOICES.get(voice_type, self.RECOMMENDED_VOICES["engaging"])
        
        voice_settings = self.VOICE_PRESETS.get(voice_type, self.VOICE_PRESETS["engaging"])
        
        payload = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": voice_settings
        }
        
        try:
            response = requests.post(
                f"{self.BASE_URL}/text-to-speech/{voice_id}/with-timestamps",
                headers=self.headers,
                json=payload,
                timeout=120
            )
            response.raise_for_status()
            
            result = response.json()
            
            # Save audio
            audio_base64 = result.get("audio_base64")
            if audio_base64:
                import base64
                audio_data = base64.b64decode(audio_base64)
                
                filename = f"tts_ts_{voice_id[:8]}_{int(time.time())}.mp3"
                local_path = self.output_dir / filename
                
                with open(local_path, 'wb') as f:
                    f.write(audio_data)
                
                return {
                    "audio_path": str(local_path),
                    "alignment": result.get("alignment", {}),
                    "characters": result.get("alignment", {}).get("characters", []),
                    "character_start_times": result.get("alignment", {}).get("character_start_times_seconds", []),
                    "character_end_times": result.get("alignment", {}).get("character_end_times_seconds", [])
                }
            
            return {"error": "No audio in response"}
            
        except Exception as e:
            logger.error(f"Error generating speech with timestamps: {e}")
            return {"error": str(e)}
    
    def get_voices(self) -> List[Voice]:
        """Get available voices"""
        try:
            response = requests.get(
                f"{self.BASE_URL}/voices",
                headers=self.headers,
                timeout=30
            )
            response.raise_for_status()
            
            voices_data = response.json().get("voices", [])
            
            return [
                Voice(
                    voice_id=v["voice_id"],
                    name=v["name"],
                    category=v.get("category", "premade"),
                    labels=v.get("labels", {}),
                    preview_url=v.get("preview_url", "")
                )
                for v in voices_data
            ]
            
        except Exception as e:
            logger.error(f"Error getting voices: {e}")
            return []
    
    def get_voice_for_content(self, tone: str, target_audience: str = "general") -> str:
        """
        Select the best voice based on content tone and audience.
        
        Args:
            tone: Content tone (engaging, educational, funny, dramatic, etc.)
            target_audience: Target audience description
        
        Returns:
            voice_id suitable for the content
        """
        
        tone_voice_map = {
            "engaging": "engaging",
            "educational": "professional",
            "funny": "energetic",
            "dramatic": "storytelling",
            "inspirational": "authoritative",
            "casual": "friendly",
            "professional": "professional"
        }
        
        voice_type = tone_voice_map.get(tone, "engaging")
        return self.RECOMMENDED_VOICES.get(voice_type, self.RECOMMENDED_VOICES["engaging"])
    
    def get_subscription_info(self) -> Dict:
        """Get subscription and usage information"""
        try:
            response = requests.get(
                f"{self.BASE_URL}/user/subscription",
                headers=self.headers,
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Error getting subscription info: {e}")
            return {}
    
    def estimate_cost(self, text: str) -> Dict:
        """Estimate the cost of generating speech for given text"""
        char_count = len(text)
        
        # ElevenLabs pricing (approximate, varies by plan)
        # Starter: ~$0.30 per 1000 characters
        cost_per_char = 0.0003
        
        estimated_cost = char_count * cost_per_char
        estimated_duration = (char_count / 5) / 150 * 60  # seconds
        
        return {
            "character_count": char_count,
            "estimated_cost_usd": round(estimated_cost, 4),
            "estimated_duration_sec": round(estimated_duration, 1),
            "cost_per_1000_chars": 0.30
        }


class MockElevenLabsService(ElevenLabsService):
    """
    Mock service for testing without API calls.
    """
    
    def __init__(self, *args, **kwargs):
        self.output_dir = Path("generated_audio")
        self.output_dir.mkdir(exist_ok=True)
        self.api_key = "mock_key"
        self.headers = {}
    
    def generate_speech(self, text: str, **kwargs) -> AudioResult:
        logger.info(f"[MOCK] Generating speech for {len(text)} characters")
        
        filename = f"mock_tts_{int(time.time())}.mp3"
        local_path = self.output_dir / filename
        local_path.touch()
        
        estimated_duration = (len(text) / 5) / 150 * 60
        
        return AudioResult(
            status="completed",
            local_path=str(local_path),
            duration_sec=estimated_duration,
            character_count=len(text),
            voice_id="mock_voice"
        )
    
    def get_voices(self) -> List[Voice]:
        return [
            Voice(
                voice_id="mock_1",
                name="Mock Voice 1",
                category="premade",
                labels={"accent": "american"}
            )
        ]
