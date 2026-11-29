"""Counting new demo users in Redis, per visitor address each hour and for everyone each day."""

from datetime import UTC, datetime

from fastapi import Request

from app.core.config import get_settings
from app.core.redis import get_redis


HOUR_SECONDS = 60 * 60
DAY_SECONDS = 24 * HOUR_SECONDS

CLIENT_IP_HEADERS = ("x-vercel-forwarded-for", "x-real-ip")


def client_ip(request: Request) -> str:

    """The visitor's address from the frontend host's header, else the direct peer, since every request comes through a proxy."""

    for name in CLIENT_IP_HEADERS:

        value = request.headers.get(name)

        if value:
            return value.split(",")[0].strip()

    return request.client.host if request.client else "unknown"


async def count_up(key: str, window_seconds: int) -> int:

    """Add one to the counter at key and return it, starting its window on the first count."""

    redis = get_redis()

    count = await redis.incr(key)

    if count == 1:
        await redis.expire(key, window_seconds)

    return count


async def take_demo_slot(ip: str) -> bool:

    """Count one new demo user for this address and for today, and say whether both counts are still within their limits."""

    settings = get_settings()
    prefix = settings.REDIS_DEMO_PREFIX
    today = datetime.now(UTC).date().isoformat()

    for_ip = await count_up(f"{prefix}:ip:{ip}", HOUR_SECONDS)

    if for_ip > settings.DEMO_MAX_PER_IP_PER_HOUR:
        return False

    for_day = await count_up(f"{prefix}:day:{today}", DAY_SECONDS)

    return for_day <= settings.DEMO_MAX_PER_DAY
