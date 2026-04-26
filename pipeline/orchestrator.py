"""
Pipeline Orchestrator
Coordinates all 4 phases of the viral content automation pipeline
"""

import logging
import json
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from services.database import DatabaseService
from services.groq_service import GroqService
from services.runway_service import RunwayService, MockRunwayService
from services.elevenlabs_service import ElevenLabsService, MockElevenLabsService
from services.trend_scraper import TrendScraper, MockTrendScraper

from .discovery import DiscoveryPhase, DiscoveryResult
from .generation import GenerationPhase, GenerationResult
from .validation import ValidationPhase, ValidationResult
from .distribution import DistributionPhase, DistributionResult

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    """Complete result of a pipeline run"""
    run_id: str = ""
    status: str = "pending"  # pending, running, completed, failed
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: datetime = None
    
    # Phase results
    discovery_result: DiscoveryResult = None
    generation_results: List[GenerationResult] = field(default_factory=list)
    validation_results: List[ValidationResult] = field(default_factory=list)
    distribution_results: List[DistributionResult] = field(default_factory=list)
    
    # Summary
    topics_discovered: int = 0
    scripts_generated: int = 0
    videos_created: int = 0
    videos_validated: int = 0
    posts_scheduled: int = 0
    
    # Errors
    errors: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "summary": {
                "topics_discovered": self.topics_discovered,
                "scripts_generated": self.scripts_generated,
                "videos_created": self.videos_created,
                "videos_validated": self.videos_validated,
                "posts_scheduled": self.posts_scheduled
            },
            "errors": self.errors
        }


class PipelineOrchestrator:
    """
    Main orchestrator for the viral content automation pipeline.
    
    Coordinates:
    - Phase 1: Discovery (trend scraping + AI scripting)
    - Phase 2: Generation (video + audio creation)
    - Phase 3: Validation (quality control + safety)
    - Phase 4: Distribution (scheduling + publishing + analytics)
    """
    
    def __init__(
        self,
        config_path: str = "config.json",
        mock_mode: bool = False
    ):
        """
        Initialize the pipeline orchestrator.
        
        Args:
            config_path: Path to configuration file
            mock_mode: Use mock services for testing (no API calls)
        """
        
        self.config = self._load_config(config_path)
        self.mock_mode = mock_mode
        
        # Initialize services
        self._init_services()
        
        # Initialize phases
        self._init_phases()
        
        # Run tracking
        self.current_run: Optional[PipelineResult] = None
        
        logger.info(f"Pipeline Orchestrator initialized (mock_mode={mock_mode})")
    
    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from JSON file"""
        
        config_file = Path(config_path)
        
        if config_file.exists():
            with open(config_file, 'r') as f:
                config = json.load(f)
        else:
            # Default configuration
            config = {
                "platforms": ["facebook", "tiktok", "youtube"],
                "niche_keywords": ["viral", "trending"],
                "content_tones": ["engaging", "educational"],
                "target_audience": "general",
                "video_duration_sec": 30,
                "aspect_ratio": "9:16",
                "video_style": "cinematic",
                "add_captions": True,
                "auto_schedule": True,
                "schedule_delay_hours": 1,
                "safety_threshold": 0.8,
                "scripts_per_trend": 1,
                "output_dir": "generated_content"
            }
            logger.warning(f"Config file not found, using defaults")
        
        # Add pipeline-specific config
        config.setdefault("pipeline", {
            "max_trends_per_run": 5,
            "max_concurrent_generations": 3,
            "auto_publish": False,
            "run_feedback_loop": True
        })
        
        return config
    
    def _init_services(self):
        """Initialize all services"""
        
        # Database
        self.db = DatabaseService()
        
        # AI Services
        if self.mock_mode:
            self.groq = None  # Will use a mock or skip
            self.runway = MockRunwayService()
            self.elevenlabs = MockElevenLabsService()
            self.trend_scraper = MockTrendScraper()
        else:
            self.groq = GroqService()
            self.runway = RunwayService()
            self.elevenlabs = ElevenLabsService()
            self.trend_scraper = TrendScraper()
    
    def _init_phases(self):
        """Initialize pipeline phases"""
        
        # Phase 1: Discovery
        if self.groq:
            self.discovery = DiscoveryPhase(
                db=self.db,
                trend_scraper=self.trend_scraper,
                groq_service=self.groq,
                config=self.config
            )
        else:
            self.discovery = None
        
        # Phase 2: Generation
        self.generation = GenerationPhase(
            db=self.db,
            runway=self.runway,
            elevenlabs=self.elevenlabs,
            groq=self.groq,
            config=self.config
        )
        
        # Phase 3: Validation
        self.validation = ValidationPhase(
            db=self.db,
            config=self.config
        )
        
        # Phase 4: Distribution
        self.distribution = DistributionPhase(
            db=self.db,
            config=self.config
        )
    
    def run_full_pipeline(
        self,
        max_trends: int = None,
        platforms: List[str] = None,
        force_topics: List[str] = None,
        skip_phases: List[str] = None
    ) -> PipelineResult:
        """
        Run the complete 4-phase pipeline.
        
        Args:
            max_trends: Override max trends to process
            platforms: Override target platforms
            force_topics: Manually specify topics instead of scraping
            skip_phases: List of phases to skip ('discovery', 'generation', 'validation', 'distribution')
        
        Returns:
            PipelineResult with complete run information
        """
        
        import uuid
        
        result = PipelineResult(
            run_id=str(uuid.uuid4())[:8],
            status="running"
        )
        self.current_run = result
        
        skip_phases = skip_phases or []
        max_trends = max_trends or self.config.get("pipeline", {}).get("max_trends_per_run", 5)
        platforms = platforms or self.config.get("platforms", ["facebook"])
        
        logger.info(f"Starting pipeline run {result.run_id}")
        logger.info(f"Platforms: {platforms}, Max trends: {max_trends}")
        
        try:
            # ==========================================
            # PHASE 1: DISCOVERY
            # ==========================================
            if "discovery" not in skip_phases and self.discovery:
                logger.info("=" * 50)
                logger.info("PHASE 1: DISCOVERY")
                logger.info("=" * 50)
                
                discovery_result = self.discovery.run(
                    max_trends=max_trends,
                    platforms=platforms,
                    force_topics=force_topics
                )
                
                result.discovery_result = discovery_result
                result.topics_discovered = discovery_result.trends_discovered
                result.scripts_generated = discovery_result.scripts_generated
                
                if discovery_result.errors:
                    result.errors.extend(discovery_result.errors)
                
                if not discovery_result.script_ids:
                    logger.warning("No scripts generated, stopping pipeline")
                    result.status = "completed"
                    result.completed_at = datetime.now()
                    return result
                
                script_ids = discovery_result.script_ids
            else:
                logger.info("Skipping Phase 1: Discovery")
                script_ids = []
            
            # ==========================================
            # PHASE 2: GENERATION
            # ==========================================
            if "generation" not in skip_phases and script_ids:
                logger.info("=" * 50)
                logger.info("PHASE 2: GENERATION")
                logger.info("=" * 50)
                
                generation_results = self.generation.run(script_ids)
                result.generation_results = generation_results
                
                # Count successful generations
                successful_content_ids = []
                for gen_result in generation_results:
                    if gen_result.status == "completed":
                        result.videos_created += 1
                        successful_content_ids.append(gen_result.content_id)
                    else:
                        result.errors.extend(gen_result.errors)
                
                content_ids = successful_content_ids
            else:
                logger.info("Skipping Phase 2: Generation")
                content_ids = []
            
            # ==========================================
            # PHASE 3: VALIDATION
            # ==========================================
            if "validation" not in skip_phases and content_ids:
                logger.info("=" * 50)
                logger.info("PHASE 3: VALIDATION")
                logger.info("=" * 50)
                
                validation_results = self.validation.run(content_ids)
                result.validation_results = validation_results
                
                # Count validated content
                validated_content_ids = []
                for val_result in validation_results:
                    if val_result.passed:
                        result.videos_validated += 1
                        validated_content_ids.append(val_result.content_id)
                    else:
                        result.errors.extend(val_result.errors)
                
                content_ids = validated_content_ids
            else:
                logger.info("Skipping Phase 3: Validation")
            
            # ==========================================
            # PHASE 4: DISTRIBUTION
            # ==========================================
            if "distribution" not in skip_phases and content_ids:
                logger.info("=" * 50)
                logger.info("PHASE 4: DISTRIBUTION")
                logger.info("=" * 50)
                
                for content_id in content_ids:
                    dist_results = self.distribution.schedule_content(
                        content_id=content_id,
                        platforms=platforms
                    )
                    result.distribution_results.extend(dist_results)
                    
                    for dist_result in dist_results:
                        if dist_result.status == "scheduled":
                            result.posts_scheduled += 1
                        elif dist_result.error_message:
                            result.errors.append(dist_result.error_message)
                
                # Optionally publish immediately
                if self.config.get("pipeline", {}).get("auto_publish", False):
                    logger.info("Auto-publishing scheduled posts...")
                    publish_results = self.distribution.publish_scheduled()
                    result.distribution_results.extend(publish_results)
            else:
                logger.info("Skipping Phase 4: Distribution")
            
            # ==========================================
            # FEEDBACK LOOP
            # ==========================================
            if self.config.get("pipeline", {}).get("run_feedback_loop", True):
                logger.info("Running feedback loop...")
                try:
                    self.distribution.run_feedback_loop()
                except Exception as e:
                    logger.error(f"Feedback loop error: {e}")
            
            result.status = "completed"
            
        except Exception as e:
            logger.error(f"Pipeline error: {e}")
            result.status = "failed"
            result.errors.append(str(e))
        
        result.completed_at = datetime.now()
        self.current_run = None
        
        # Log summary
        logger.info("=" * 50)
        logger.info("PIPELINE COMPLETE")
        logger.info("=" * 50)
        logger.info(f"Run ID: {result.run_id}")
        logger.info(f"Status: {result.status}")
        logger.info(f"Topics discovered: {result.topics_discovered}")
        logger.info(f"Scripts generated: {result.scripts_generated}")
        logger.info(f"Videos created: {result.videos_created}")
        logger.info(f"Videos validated: {result.videos_validated}")
        logger.info(f"Posts scheduled: {result.posts_scheduled}")
        if result.errors:
            logger.warning(f"Errors: {len(result.errors)}")
        
        return result
    
    def run_discovery_only(
        self,
        max_trends: int = 5,
        platforms: List[str] = None,
        force_topics: List[str] = None
    ) -> DiscoveryResult:
        """Run only the discovery phase"""
        
        if not self.discovery:
            raise ValueError("Discovery phase not available (mock mode or missing API keys)")
        
        return self.discovery.run(
            max_trends=max_trends,
            platforms=platforms,
            force_topics=force_topics
        )
    
    def run_generation_for_scripts(
        self,
        script_ids: List[str]
    ) -> List[GenerationResult]:
        """Run generation for specific scripts"""
        
        return self.generation.run(script_ids)
    
    def run_validation_for_content(
        self,
        content_ids: List[str]
    ) -> List[ValidationResult]:
        """Run validation for specific content"""
        
        return self.validation.run(content_ids)
    
    def schedule_content(
        self,
        content_id: str,
        platforms: List[str] = None
    ) -> List[DistributionResult]:
        """Schedule content for distribution"""
        
        return self.distribution.schedule_content(
            content_id=content_id,
            platforms=platforms
        )
    
    def publish_scheduled_posts(
        self,
        platform: str = None
    ) -> List[DistributionResult]:
        """Publish all scheduled posts"""
        
        return self.distribution.publish_scheduled(platform)
    
    def fetch_analytics(self) -> None:
        """Fetch and process analytics"""
        
        self.distribution.run_feedback_loop()
    
    def get_pipeline_status(self) -> Dict:
        """Get current pipeline status"""
        
        return {
            "current_run": self.current_run.to_dict() if self.current_run else None,
            "mock_mode": self.mock_mode,
            "config": {
                "platforms": self.config.get("platforms"),
                "max_trends_per_run": self.config.get("pipeline", {}).get("max_trends_per_run"),
                "auto_publish": self.config.get("pipeline", {}).get("auto_publish")
            }
        }
    
    def setup_database(self) -> bool:
        """Initialize database tables"""
        
        script_path = Path("scripts/001_create_tables.sql")
        if script_path.exists():
            return self.db.execute_script(str(script_path))
        else:
            logger.error(f"Database script not found: {script_path}")
            return False


def create_pipeline(
    config_path: str = "config.json",
    mock_mode: bool = False
) -> PipelineOrchestrator:
    """
    Factory function to create a pipeline orchestrator.
    
    Args:
        config_path: Path to configuration file
        mock_mode: Use mock services for testing
    
    Returns:
        Configured PipelineOrchestrator
    """
    
    return PipelineOrchestrator(
        config_path=config_path,
        mock_mode=mock_mode
    )
