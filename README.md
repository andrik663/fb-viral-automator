# FB Viral Automator

A professional Python tool that merges two video sessions into a polished 30-second clip and uploads it to a Facebook Page via the Graph API.

## Features

- **Smart merging** — normalises resolution, FPS, and applies a smooth crossfade transition between clips.
- **Configurable duration** — default 30 s; change via config.
- **Facebook Graph API upload** with automatic retry on rate limits and transient errors.
- **Professional logging** — every step (merge, upload, success/failure) is timestamped and logged.
- **Dual config** — supports both `.env` and `config.json`.

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure credentials

Copy the template and fill in your Facebook Page credentials:

```bash
cp .env.template .env
# Edit .env with your values
```

**Required values:**

| Variable              | Description                                       |
|-----------------------|---------------------------------------------------|
| `PAGE_ACCESS_TOKEN`   | Long-lived Page Access Token from Facebook Graph   |
| `PAGE_ID`             | Numeric ID of your Facebook Page                   |
| `VIDEO_TITLE`         | Title shown on the uploaded video                  |
| `VIDEO_DESCRIPTION`   | Description / caption for the video                |

**Optional values:**

| Variable              | Default              | Description                           |
|-----------------------|----------------------|---------------------------------------|
| `MERGED_DURATION`     | `30`                 | Target length of the merged video (s) |
| `CROSSFADE_DURATION`  | `1.0`                | Length of the crossfade transition (s) |
| `OUTPUT_FILENAME`     | `merged_output.mp4`  | Name of the merged output file        |

Alternatively, edit `config.json` directly (`.env` takes precedence).

### 3. Add your video files

Place two video files in the project root:

```
fb-viral-automator/
├── session1.mp4   ← first clip
├── session2.mp4   ← second clip
└── automator.py
```

### 4. Run

```bash
python automator.py
```

The tool will:
1. Load and validate both video files.
2. Normalise resolution and frame rate.
3. Trim clips so the combined output is ~30 s with a smooth crossfade.
4. Export `merged_output.mp4`.
5. Upload the merged video to your Facebook Page (if credentials are set).

## Obtaining a Facebook Page Access Token

1. Go to [Facebook Developer Portal](https://developers.facebook.com/).
2. Create an app (type: **Business**).
3. Add the **Pages** product.
4. In the **Graph API Explorer**, select your page and request the `pages_manage_posts`, `pages_read_engagement`, and `publish_video` permissions.
5. Generate a **User Access Token**, then exchange it for a long-lived token.
6. Use the long-lived token to get a **Page Access Token** via:
   ```
   GET /{page-id}?fields=access_token&access_token={long-lived-user-token}
   ```

## Project Structure

```
fb-viral-automator/
├── automator.py          # Main script
├── config.json           # JSON config template
├── .env.template         # Env-var config template
├── requirements.txt      # Python dependencies
├── README.md             # This file
└── tests/
    └── test_automator.py # Unit tests
```

## Running Tests

```bash
python -m pytest tests/ -x -q
```

## Troubleshooting

| Symptom                          | Fix                                                          |
|----------------------------------|--------------------------------------------------------------|
| `FileNotFoundError: session1.mp4`| Place your input videos in the project root                  |
| `Rate limited (code 4/32)`       | The tool auto-retries; wait or reduce upload frequency       |
| `Facebook API error 190`         | Your access token has expired — generate a new one           |
| `Video file is empty`            | Re-download or re-export the source video                    |
