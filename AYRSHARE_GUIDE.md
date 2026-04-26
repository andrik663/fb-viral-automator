# Simplified Omni-Channel Guide (Ayrshare)

To make setup as easy as possible for users, we now use **Ayrshare** as our unified publishing engine.

### 1. Why Ayrshare?
Instead of creating 3 different Developer Apps (Facebook, YouTube, TikTok), you only need **ONE** API Key. 

### 2. Setup
1. Sign up at [Ayrshare.com](https://www.ayrshare.com/).
2. Connect your Facebook, YouTube, and TikTok accounts in the Ayrshare dashboard.
3. Copy your **API Key** into `.env`:
   ```bash
   AYRSHARE_API_KEY=your_key_here
   ```

### 3. Usage
In your `config.json`, simply list the platforms:
```json
{
  "platforms": ["facebook", "youtube", "tiktok", "instagram"]
}
```
The system will automatically post to all of them simultaneously using the single API key.
