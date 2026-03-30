"""Retry utility with exponential backoff for HTTP requests."""

import asyncio
import logging
from typing import Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def retry_with_backoff(
    fn: Callable,
    max_retries: int = 3,
    base_delay: float = 2.0,
    max_delay: float = 30.0,
    retry_on: tuple = (429, 500, 502, 503),
    name: str = "request",
) -> T:
    """Retry an async function with exponential backoff on specific HTTP errors.

    Works with both httpx responses (checks status_code) and anthropic SDK (checks error code).
    """
    last_error = None

    for attempt in range(max_retries + 1):
        try:
            result = await fn()
            return result

        except Exception as e:
            last_error = e
            error_str = str(e)

            # Check if it's a retryable error
            is_retryable = False

            # httpx / HTTP status codes
            for code in retry_on:
                if str(code) in error_str:
                    is_retryable = True
                    break

            # Anthropic SDK rate limit
            if "rate_limit" in error_str.lower() or "overloaded" in error_str.lower():
                is_retryable = True

            if not is_retryable or attempt >= max_retries:
                raise

            delay = min(base_delay * (2 ** attempt), max_delay)
            logger.warning(
                f"  {name} failed (attempt {attempt + 1}/{max_retries + 1}), "
                f"retrying in {delay:.1f}s: {error_str[:100]}"
            )
            await asyncio.sleep(delay)

    raise last_error
