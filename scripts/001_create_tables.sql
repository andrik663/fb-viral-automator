-- FB Viral Automator Database Schema
-- Version: 1.0.0

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================
-- TRENDING TOPICS TABLE
-- Stores discovered trending topics from platforms
-- ============================================
CREATE TABLE IF NOT EXISTS trending_topics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    platform VARCHAR(50) NOT NULL, -- 'tiktok', 'facebook', 'youtube'
    keyword VARCHAR(255) NOT NULL,
    trend_score DECIMAL(5,2) DEFAULT 0,
    hashtags TEXT[], -- Array of related hashtags
    discovered_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================
-- AI SCRIPTS TABLE
-- Stores AI-generated content scripts
-- ============================================
CREATE TABLE IF NOT EXISTS ai_scripts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    topic_id UUID REFERENCES trending_topics(id) ON DELETE SET NULL,
    title VARCHAR(500) NOT NULL,
    script_text TEXT NOT NULL,
    caption TEXT,
    hashtags TEXT[],
    target_duration_sec INTEGER DEFAULT 30,
    tone VARCHAR(50) DEFAULT 'engaging', -- 'engaging', 'educational', 'funny', 'dramatic'
    llm_model VARCHAR(100) DEFAULT 'groq/llama-3.3-70b-versatile',
    generation_params JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================
-- CONTENT TABLE
-- Stores generated video content metadata
-- ============================================
CREATE TABLE IF NOT EXISTS content (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    script_id UUID REFERENCES ai_scripts(id) ON DELETE SET NULL,
    status VARCHAR(50) DEFAULT 'pending', -- 'pending', 'generating', 'processing', 'ready', 'failed', 'published'
    
    -- Video generation details
    video_prompt TEXT,
    video_service VARCHAR(50) DEFAULT 'runwayml', -- 'runwayml', 'pika', 'heygen'
    video_url TEXT,
    video_local_path TEXT,
    
    -- Audio/TTS details
    tts_service VARCHAR(50) DEFAULT 'elevenlabs',
    audio_url TEXT,
    audio_local_path TEXT,
    
    -- Final composed video
    final_video_path TEXT,
    duration_sec DECIMAL(6,2),
    resolution VARCHAR(20) DEFAULT '1080x1920', -- 9:16 aspect ratio
    file_size_bytes BIGINT,
    
    -- Validation results
    validation_passed BOOLEAN DEFAULT FALSE,
    validation_errors JSONB DEFAULT '[]',
    safety_score DECIMAL(3,2), -- 0.00 to 1.00
    
    -- Metadata
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================
-- POSTS TABLE
-- Stores published post information
-- ============================================
CREATE TABLE IF NOT EXISTS posts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    content_id UUID REFERENCES content(id) ON DELETE SET NULL,
    platform VARCHAR(50) NOT NULL, -- 'facebook', 'tiktok', 'youtube', 'instagram'
    
    -- Post details
    post_id VARCHAR(255), -- Platform's post ID
    post_url TEXT,
    caption TEXT,
    hashtags TEXT[],
    
    -- Scheduling
    scheduled_at TIMESTAMP WITH TIME ZONE,
    published_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(50) DEFAULT 'scheduled', -- 'scheduled', 'publishing', 'published', 'failed'
    
    -- Error handling
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,
    
    -- Metadata
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================
-- ANALYTICS TABLE
-- Stores performance metrics for feedback loop
-- ============================================
CREATE TABLE IF NOT EXISTS analytics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    post_id UUID REFERENCES posts(id) ON DELETE CASCADE,
    
    -- Engagement metrics
    views BIGINT DEFAULT 0,
    likes BIGINT DEFAULT 0,
    comments BIGINT DEFAULT 0,
    shares BIGINT DEFAULT 0,
    saves BIGINT DEFAULT 0,
    
    -- Calculated metrics
    engagement_rate DECIMAL(5,4) DEFAULT 0, -- (likes + comments + shares) / views
    virality_score DECIMAL(5,2) DEFAULT 0, -- Custom score based on growth rate
    
    -- Time-based tracking
    fetched_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    hours_since_post INTEGER,
    
    -- Raw API response
    raw_data JSONB DEFAULT '{}',
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================
-- AI LEARNING TABLE
-- Stores insights for AI optimization feedback loop
-- ============================================
CREATE TABLE IF NOT EXISTS ai_learning (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- What was learned
    insight_type VARCHAR(50) NOT NULL, -- 'topic_performance', 'caption_style', 'hashtag_effectiveness', 'timing'
    insight_data JSONB NOT NULL,
    
    -- Performance context
    sample_size INTEGER DEFAULT 0,
    confidence_score DECIMAL(3,2) DEFAULT 0, -- 0.00 to 1.00
    
    -- Recommendations
    recommendations JSONB DEFAULT '[]',
    
    -- Validity
    valid_from TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    valid_until TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT TRUE,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================
-- PEAK HOURS TABLE
-- Stores optimal posting times per platform
-- ============================================
CREATE TABLE IF NOT EXISTS peak_hours (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    platform VARCHAR(50) NOT NULL,
    day_of_week INTEGER NOT NULL, -- 0 = Sunday, 6 = Saturday
    hour INTEGER NOT NULL, -- 0-23
    engagement_score DECIMAL(5,2) DEFAULT 0,
    sample_size INTEGER DEFAULT 0,
    last_updated TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    UNIQUE(platform, day_of_week, hour)
);

-- ============================================
-- INDEXES FOR PERFORMANCE
-- ============================================
CREATE INDEX IF NOT EXISTS idx_trending_topics_platform ON trending_topics(platform);
CREATE INDEX IF NOT EXISTS idx_trending_topics_discovered ON trending_topics(discovered_at DESC);
CREATE INDEX IF NOT EXISTS idx_content_status ON content(status);
CREATE INDEX IF NOT EXISTS idx_posts_platform_status ON posts(platform, status);
CREATE INDEX IF NOT EXISTS idx_posts_scheduled ON posts(scheduled_at);
CREATE INDEX IF NOT EXISTS idx_analytics_post_id ON analytics(post_id);
CREATE INDEX IF NOT EXISTS idx_analytics_fetched ON analytics(fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_learning_type ON ai_learning(insight_type);
CREATE INDEX IF NOT EXISTS idx_peak_hours_platform ON peak_hours(platform);

-- ============================================
-- SEED INITIAL PEAK HOURS DATA
-- Based on general social media best practices
-- ============================================
INSERT INTO peak_hours (platform, day_of_week, hour, engagement_score) VALUES
    -- Facebook peak hours
    ('facebook', 0, 9, 75), ('facebook', 0, 12, 80), ('facebook', 0, 19, 85),
    ('facebook', 1, 9, 70), ('facebook', 1, 13, 85), ('facebook', 1, 19, 80),
    ('facebook', 2, 9, 75), ('facebook', 2, 13, 90), ('facebook', 2, 19, 85),
    ('facebook', 3, 9, 80), ('facebook', 3, 12, 85), ('facebook', 3, 19, 90),
    ('facebook', 4, 9, 75), ('facebook', 4, 13, 85), ('facebook', 4, 19, 80),
    ('facebook', 5, 9, 70), ('facebook', 5, 12, 75), ('facebook', 5, 19, 85),
    ('facebook', 6, 10, 80), ('facebook', 6, 13, 85), ('facebook', 6, 19, 90),
    -- TikTok peak hours
    ('tiktok', 0, 10, 80), ('tiktok', 0, 14, 85), ('tiktok', 0, 21, 90),
    ('tiktok', 1, 12, 75), ('tiktok', 1, 16, 80), ('tiktok', 1, 21, 85),
    ('tiktok', 2, 9, 70), ('tiktok', 2, 15, 85), ('tiktok', 2, 21, 90),
    ('tiktok', 3, 10, 75), ('tiktok', 3, 14, 80), ('tiktok', 3, 21, 85),
    ('tiktok', 4, 12, 80), ('tiktok', 4, 17, 85), ('tiktok', 4, 21, 90),
    ('tiktok', 5, 11, 85), ('tiktok', 5, 15, 90), ('tiktok', 5, 21, 95),
    ('tiktok', 6, 10, 85), ('tiktok', 6, 14, 90), ('tiktok', 6, 20, 95),
    -- YouTube Shorts peak hours
    ('youtube', 0, 9, 70), ('youtube', 0, 15, 80), ('youtube', 0, 20, 85),
    ('youtube', 1, 14, 75), ('youtube', 1, 17, 80), ('youtube', 1, 21, 85),
    ('youtube', 2, 14, 80), ('youtube', 2, 18, 85), ('youtube', 2, 21, 90),
    ('youtube', 3, 12, 75), ('youtube', 3, 17, 85), ('youtube', 3, 21, 85),
    ('youtube', 4, 15, 80), ('youtube', 4, 18, 85), ('youtube', 4, 21, 90),
    ('youtube', 5, 9, 85), ('youtube', 5, 12, 90), ('youtube', 5, 18, 95),
    ('youtube', 6, 9, 80), ('youtube', 6, 12, 85), ('youtube', 6, 18, 90)
ON CONFLICT (platform, day_of_week, hour) DO NOTHING;
