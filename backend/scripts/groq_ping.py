"""Tiny Groq check from INSIDE a container: which key does it hold, and what limits does Groq report for it?

    docker compose exec celery_worker python scripts/groq_ping.py
    docker compose exec backend python scripts/groq_ping.py

Sends ONE 1-token request (a few tokens of quota). Prints only the LAST 6 characters of the key. No retries, so an
error is reported immediately and in full (the 429 text names the organization and the exact limit hit).
"""

import os
import sys

# make `app` importable when run as `python scripts/<name>.py` (only the scripts folder is on the path then)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from groq import Groq

from app.core.config import settings

LIMIT_HEADERS = (
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "retry-after",
)


def show(headers) -> dict:
    return {k: headers.get(k) for k in LIMIT_HEADERS if headers.get(k) is not None}


def main():
    key = settings.groq_api_key or ""
    print(
        f"key in this container ends with: ...{key[-6:]}   model: {settings.groq_vision_model}"
    )
    client = Groq(api_key=key, max_retries=0)
    try:
        raw = client.chat.completions.with_raw_response.create(
            model=settings.groq_vision_model,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=1,
        )
        print("RESULT: OK. Groq accepted the call. Limits reported:", show(raw.headers))
    except Exception as exc:  # report everything the API says
        print(f"RESULT: ERROR {type(exc).__name__}")
        print(str(exc)[:900])
        response = getattr(exc, "response", None)
        if response is not None:
            print("limits reported:", show(response.headers))


if __name__ == "__main__":
    main()
