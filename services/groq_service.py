"""
Groq LLM Service for FB Viral Automator
Handles AI script generation, caption writing, and hashtag optimization
"""

import os
import json
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

try:
    from groq import Groq
except ImportError:
    Groq = None

logger = logging.getLogger(__name__)


@dataclass
class GeneratedScript:
    """Container for AI-generated viral content script"""
    title: str
    hook: str  # First 3 seconds attention grabber
    script: str  # Full narration/script
    caption: str  # Social media caption
    hashtags: List[str]
    cta: str  # Call to action
    video_prompt: str  # Prompt for video generation
    estimated_duration: int  # seconds
    tone: str
    metadata: Dict = None


class GroqService:
    """
    Groq LLM service for generating viral content scripts.
    Uses Llama 3.3 70B for high-quality, fast inference.
    """
    
    DEFAULT_MODEL = "llama-3.3-70b-versatile"
    FAST_MODEL = "llama-3.1-8b-instant"
    
    TONE_PROMPTS = {
        "engaging": "Be energetic, use power words, create curiosity gaps",
        "educational": "Be informative, use facts and statistics, explain simply",
        "funny": "Use humor, wit, unexpected twists, relatable situations",
        "dramatic": "Build tension, use emotional language, create urgency",
        "inspirational": "Be uplifting, use motivational language, share wisdom",
        "controversial": "Present opposing viewpoints, spark debate, be bold"
    }
    
    def __init__(self, api_key: Optional[str] = None):
        if Groq is None:
            raise ImportError("groq package is required. Install with: pip install groq")
        
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY environment variable is required")
        
        self.client = Groq(api_key=self.api_key)
        self.model = self.DEFAULT_MODEL
    
    def generate_viral_script(
        self,
        topic: str,
        platform: str = "facebook",
        tone: str = "engaging",
        duration_sec: int = 30,
        target_audience: str = "general",
        trending_hashtags: List[str] = None,
        insights: List[Dict] = None
    ) -> GeneratedScript:
        """
        Generate a complete viral video script optimized for the target platform.
        
        Args:
            topic: The main topic/keyword to create content about
            platform: Target platform (facebook, tiktok, youtube)
            tone: Content tone (engaging, educational, funny, dramatic, inspirational)
            duration_sec: Target video duration in seconds
            target_audience: Description of target audience
            trending_hashtags: List of currently trending hashtags to consider
            insights: AI learning insights from past performance
        
        Returns:
            GeneratedScript with all content elements
        """
        
        # Build context from insights
        insights_context = ""
        if insights:
            top_insights = insights[:3]
            insights_context = f"""
            
PERFORMANCE INSIGHTS (optimize based on these):
{json.dumps(top_insights, indent=2)}
"""
        
        # Build hashtag context
        hashtag_context = ""
        if trending_hashtags:
            hashtag_context = f"\nTrending hashtags to consider: {', '.join(trending_hashtags[:10])}"
        
        tone_instruction = self.TONE_PROMPTS.get(tone, self.TONE_PROMPTS["engaging"])
        
        system_prompt = f"""You are a viral content strategist and scriptwriter specializing in short-form video content for {platform}. 
Your scripts consistently achieve high engagement rates by following proven viral formulas.

PLATFORM-SPECIFIC RULES for {platform.upper()}:
- Hook must capture attention in first 1-3 seconds
- Use pattern interrupts every 5-7 seconds
- End with a strong CTA that encourages engagement
- Optimize for {platform}'s algorithm (watch time, shares, saves)

TONE: {tone_instruction}

STRUCTURE for {duration_sec} second video:
1. HOOK (0-3 sec): Shocking statement, question, or visual that stops scrolling
2. CONTEXT (3-8 sec): Quick setup of the situation
3. CONTENT (8-{duration_sec-5} sec): Main value/entertainment, use loops and patterns
4. CTA ({duration_sec-5}-{duration_sec} sec): Call to action that drives engagement
{insights_context}
{hashtag_context}

OUTPUT FORMAT: You must respond with valid JSON only, no markdown code blocks."""

        user_prompt = f"""Create a viral video script about: {topic}

Target audience: {target_audience}
Duration: {duration_sec} seconds

Generate a complete script with the following JSON structure:
{{
    "title": "Catchy title for the video (under 100 chars)",
    "hook": "The first 3 seconds - must stop the scroll",
    "script": "Full narration script with [VISUAL CUE] markers for key moments",
    "caption": "Platform-optimized caption (under 300 chars, include emojis sparingly)",
    "hashtags": ["list", "of", "10-15", "relevant", "hashtags"],
    "cta": "Call to action text",
    "video_prompt": "Detailed prompt for AI video generation describing visuals, style, and motion",
    "estimated_duration": {duration_sec}
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.8,
                max_tokens=2000,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            
            return GeneratedScript(
                title=result.get("title", ""),
                hook=result.get("hook", ""),
                script=result.get("script", ""),
                caption=result.get("caption", ""),
                hashtags=result.get("hashtags", []),
                cta=result.get("cta", ""),
                video_prompt=result.get("video_prompt", ""),
                estimated_duration=result.get("estimated_duration", duration_sec),
                tone=tone,
                metadata={
                    "model": self.model,
                    "platform": platform,
                    "topic": topic,
                    "target_audience": target_audience
                }
            )
            
        except Exception as e:
            logger.error(f"Error generating script: {e}")
            raise
    
    def optimize_caption(
        self,
        caption: str,
        platform: str,
        performance_data: Dict = None
    ) -> str:
        """Optimize a caption based on platform best practices and performance data"""
        
        context = ""
        if performance_data:
            context = f"\nPast performance insights: {json.dumps(performance_data)}"
        
        prompt = f"""Optimize this social media caption for {platform}:

Original: {caption}
{context}

Rules:
1. Keep under 300 characters
2. Add 1-2 relevant emojis (not excessive)
3. Include a question or CTA to drive comments
4. Make the first line attention-grabbing
5. For {platform}, optimize for the algorithm

Return ONLY the optimized caption text, nothing else."""

        try:
            response = self.client.chat.completions.create(
                model=self.FAST_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error optimizing caption: {e}")
            return caption
    
    def generate_hashtags(
        self,
        topic: str,
        platform: str,
        existing_hashtags: List[str] = None,
        trending_hashtags: List[str] = None
    ) -> List[str]:
        """Generate optimized hashtags for a topic"""
        
        context = ""
        if trending_hashtags:
            context += f"\nCurrently trending: {', '.join(trending_hashtags[:10])}"
        if existing_hashtags:
            context += f"\nAlready using: {', '.join(existing_hashtags)}"
        
        prompt = f"""Generate optimal hashtags for a {platform} video about: {topic}
{context}

Rules:
1. Mix of high-volume (1-3) and niche (5-7) hashtags
2. Include 2-3 trending hashtags if relevant
3. Total 10-15 hashtags
4. No spaces in hashtags
5. Lowercase only

Return ONLY a JSON array of hashtags, e.g., ["hashtag1", "hashtag2"]"""

        try:
            response = self.client.chat.completions.create(
                model=self.FAST_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=300,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # Handle both array and object responses
            if isinstance(result, list):
                return result
            elif isinstance(result, dict) and "hashtags" in result:
                return result["hashtags"]
            else:
                return list(result.values())[0] if result else []
                
        except Exception as e:
            logger.error(f"Error generating hashtags: {e}")
            return existing_hashtags or []
    
    def analyze_trend_opportunity(
        self,
        trend_data: Dict,
        niche_keywords: List[str]
    ) -> Dict:
        """Analyze if a trend is a good opportunity for content creation"""
        
        prompt = f"""Analyze this trending topic for viral content potential:

Trend data: {json.dumps(trend_data)}
Our niche keywords: {', '.join(niche_keywords)}

Evaluate and return JSON:
{{
    "relevance_score": 0-100,
    "viral_potential": 0-100,
    "competition_level": "low/medium/high",
    "recommended_angle": "Suggested unique angle for content",
    "content_ideas": ["idea1", "idea2", "idea3"],
    "risk_assessment": "low/medium/high",
    "recommendation": "create/skip/wait"
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=500,
                response_format={"type": "json_object"}
            )
            
            return json.loads(response.choices[0].message.content)
            
        except Exception as e:
            logger.error(f"Error analyzing trend: {e}")
            return {
                "relevance_score": 50,
                "viral_potential": 50,
                "competition_level": "medium",
                "recommendation": "skip"
            }
    
    def generate_video_prompt(
        self,
        script: str,
        style: str = "cinematic",
        aspect_ratio: str = "9:16"
    ) -> str:
        """Generate an optimized prompt for AI video generation"""
        
        prompt = f"""Create a detailed video generation prompt based on this script:

Script: {script}

Requirements:
- Style: {style}
- Aspect ratio: {aspect_ratio} (vertical for short-form)
- Must be visually engaging and match the script's energy
- Include specific visual descriptions, camera movements, lighting

Format the prompt for AI video generators like RunwayML Gen-3.
Return ONLY the video prompt, nothing else."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
                max_tokens=500
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error generating video prompt: {e}")
            return f"Cinematic vertical video, {style} style, engaging visuals matching: {script[:200]}"
    
    def generate_content_variations(
        self,
        base_script: GeneratedScript,
        num_variations: int = 3
    ) -> List[GeneratedScript]:
        """Generate variations of a script for A/B testing"""
        
        prompt = f"""Create {num_variations} variations of this viral video script.
Keep the same topic but vary:
- Hook style (question, statement, controversy)
- Tone (more serious, funnier, more dramatic)
- CTA approach

Original script:
Title: {base_script.title}
Hook: {base_script.hook}
Script: {base_script.script[:500]}...

Return JSON array with {num_variations} complete script objects, each with:
title, hook, script, caption, hashtags, cta, video_prompt, estimated_duration"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.9,
                max_tokens=3000,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            variations = result.get("variations", result.get("scripts", []))
            
            return [
                GeneratedScript(
                    title=v.get("title", ""),
                    hook=v.get("hook", ""),
                    script=v.get("script", ""),
                    caption=v.get("caption", ""),
                    hashtags=v.get("hashtags", []),
                    cta=v.get("cta", ""),
                    video_prompt=v.get("video_prompt", ""),
                    estimated_duration=v.get("estimated_duration", base_script.estimated_duration),
                    tone=base_script.tone,
                    metadata={"variation_of": base_script.title}
                )
                for v in variations[:num_variations]
            ]
            
        except Exception as e:
            logger.error(f"Error generating variations: {e}")
            return []
