# Video Quality & Upscaling Guide

### 1. Upscaling Feature
You can now upgrade your video quality from 720p (common for AI generators) to **1080p Full HD** automatically.

### 2. How to Enable
In your `config.json`, simply set the toggle to `true`:
```json
{
  "upscale_enabled": true
}
```
If set to `false`, the system will skip upscaling to save processing time.

### 3. Logic
- The system first merges all sessions into a temporary video.
- If `upscale_enabled` is true, it uses the **Lanczos High-Quality Interpolation** algorithm to rescale the video to 1080p.
- The upscaling process is local and free, using optimized FFmpeg filters.
