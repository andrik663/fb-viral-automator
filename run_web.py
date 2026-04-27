#!/usr/bin/env python3
"""Start the FB Viral Automator web dashboard."""

import uvicorn


def main():
    uvicorn.run(
        "web.app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )


if __name__ == "__main__":
    main()
