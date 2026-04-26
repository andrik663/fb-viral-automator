# Dashboard & Analysis Guide

### 1. History Tracking
Every time a user runs the automation, a `history.json` is updated in their folder. 
This serves as your **Analysis Dashboard** to see:
- What was published successfully.
- What failed.
- The AI captions used.

### 2. Draft System
If a video fails to upload (due to API limits, network, or invalid tokens), it is NOT deleted. 
It is automatically moved to the `/drafts/<user_id>/` folder so you can review and re-upload it manually later.

### 3. Real-time Notifications
Set up `TELEGRAM_BOT_TOKEN` in your `.env` to receive instant alerts on your phone whenever:
- ✅ A video is live on Facebook.
- ⚠️ A video was moved to drafts.
- ❌ A system error occurred.
