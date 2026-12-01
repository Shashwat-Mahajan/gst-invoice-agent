"""
backend/app/api/limits.py

The rate limits in force, in one place so they are easy to read and change,
plus the helpers the routes use. The limiter itself is services/rate_limit.py.

- Login: counts FAILED attempts per (client address, email). A correct login
  clears the count. Six wrong passwords in a row from one address for one
  account are refused for the rest of the 15 minutes, even with the right one.
- Registration: any attempt, per client address.
- Upload: any attempt, per user. 120 per 10 minutes leaves room for the
  100-invoice benchmark run and a multi-file desk upload.

Known limits: the counters are per process and are cleared by a restart
(restarting the backend is also the way to clear a lockout while testing).
Behind a reverse proxy every request arrives from the proxy's address, so
registration would be limited for all users together until the proxy's
forwarded-address header is trusted deliberately; it is not trusted here
because a client can forge it.
"""

from fastapi import HTTPException, Request, status

from app.services.rate_limit import RateLimiter

LOGIN_FAILURES = RateLimiter(max_events=5, window_seconds=15 * 60)
REGISTRATIONS = RateLimiter(max_events=20, window_seconds=60 * 60)
UPLOADS = RateLimiter(max_events=120, window_seconds=10 * 60)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def too_many_requests(wait_seconds: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many attempts. Try again in {wait_seconds} seconds.",
        headers={"Retry-After": str(wait_seconds)},
    )
