import asyncio
import json
import logging
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from app.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]

BASE_URL = "https://www.tradingview.com/symbols"
CHART_IMAGE_BASE = "https://s3.tradingview.com"
SCREENSHOT_DIR = Path("screenshots")


class TradingViewIdeasScraper(BaseScraper):
    """Custom TradingView ideas scraper with exchange filtering, chart images, and comments."""

    def __init__(self, exchange: str = "BINANCE"):
        self.exchange = exchange
        self.headers = {"user-agent": random.choice(USER_AGENTS)}

    async def scrape(
        self,
        symbol: str = "BTCUSD",
        watermark: datetime | None = None,
        initial_pages: int = 5,
        max_pages: int = 50,
        sort: str = "recent",
        scrape_comments: bool = True,
    ) -> list[dict[str, Any]]:
        """Scrape TradingView ideas.

        If watermark is set: paginate until we hit an idea with timestamp <= watermark.
        If watermark is None (first run): scrape `initial_pages` pages.
        """
        all_results: list[dict[str, Any]] = []
        page = 1
        hit_watermark = False

        async with httpx.AsyncClient(timeout=15, headers=self.headers) as client:
            while page <= max_pages:
                logger.info(f"Scraping {symbol} page {page}/{max_pages}...")

                ideas = await self._fetch_page(client, symbol, page, sort)
                if not ideas:
                    logger.info(f"No more ideas returned for {symbol} at page {page}")
                    break

                normalized = [self._normalize(idea, symbol) for idea in ideas]

                if watermark is not None:
                    # Ensure watermark is timezone-aware for comparison
                    wm = watermark if watermark.tzinfo else watermark.replace(tzinfo=timezone.utc)
                    new_ideas = [r for r in normalized if r["timestamp"] > wm]
                    all_results.extend(new_ideas)

                    if len(new_ideas) < len(normalized):
                        hit_watermark = True
                        logger.info(
                            f"Hit watermark at page {page} "
                            f"(watermark: {watermark.isoformat()}, "
                            f"kept {len(new_ideas)}/{len(normalized)} ideas)"
                        )
                        break
                else:
                    # No watermark (first run): scrape initial_pages
                    all_results.extend(normalized)
                    if page >= initial_pages:
                        logger.info(f"Completed initial scrape of {initial_pages} pages")
                        break

                page += 1
                await asyncio.sleep(1)

            # Download chart images (fast, HTTP only)
            await self._download_chart_images(client, all_results)

        # Scrape comments with Playwright (slow, only for ideas with comments)
        if scrape_comments and all_results:
            await self._scrape_comments(all_results)

        logger.info(
            f"Scraped {len(all_results)} ideas for {symbol} "
            f"({page} pages, sort={sort}, exchange={self.exchange})"
        )
        return all_results

    async def _fetch_page(
        self, client: httpx.AsyncClient, symbol: str, page: int, sort: str
    ) -> list[dict]:
        """Fetch a single page of ideas from TradingView's JSON endpoint."""
        if page == 1:
            url = f"{BASE_URL}/{symbol}/ideas/"
        else:
            url = f"{BASE_URL}/{symbol}/ideas/page-{page}/"

        params: dict[str, str] = {"component-data-only": "1"}
        if sort == "recent":
            params["sort"] = "recent"
        if self.exchange:
            params["exchange"] = self.exchange

        try:
            resp = await client.get(url, params=params)
            if resp.status_code != 200:
                logger.error(f"HTTP {resp.status_code} for {url}")
                return []

            if "Captcha Challenge" in resp.text:
                logger.error(f"Captcha encountered on page {page}")
                return []

            data = resp.json()
            items = data.get("data", {}).get("ideas", {}).get("data", {}).get("items", [])
            return items

        except Exception as e:
            logger.error(f"Failed to fetch page {page}: {e}")
            return []

    def _normalize(self, raw: dict, symbol: str) -> dict[str, Any]:
        """Normalize a raw idea item from TradingView's JSON response."""
        ts = raw.get("date_timestamp", 0)
        if isinstance(ts, (int, float)) and ts > 0:
            timestamp = datetime.fromtimestamp(ts, tz=timezone.utc)
        else:
            timestamp = datetime.now(timezone.utc)

        chart_url = raw.get("chart_url", "")
        tradingview_id = chart_url.strip("/").split("/")[-1] if chart_url else raw.get("name", "")[:80]

        return {
            "tradingview_id": tradingview_id,
            "symbol": symbol,
            "title": raw.get("name", "Untitled"),
            "description": raw.get("description", ""),
            "author": raw.get("user", {}).get("username", "unknown"),
            "chart_url": chart_url,
            "idea_url": chart_url,
            "likes": int(raw.get("likes_count", 0)),
            "comments_count": int(raw.get("comments_count", 0)),
            "label": "",
            "timestamp": timestamp,
            "comments_json": None,
            "screenshot_path": None,
        }

    async def _download_chart_images(
        self, client: httpx.AsyncClient, ideas: list[dict[str, Any]]
    ) -> None:
        """Download chart preview images from TradingView's S3 CDN.

        URL pattern: https://s3.tradingview.com/{first_char}/{idea_id}_big.png
        """
        SCREENSHOT_DIR.mkdir(exist_ok=True)

        for idea in ideas:
            tid = idea["tradingview_id"]
            if not tid:
                continue

            output_path = SCREENSHOT_DIR / f"{tid}.png"
            if output_path.exists():
                idea["screenshot_path"] = str(output_path)
                continue

            # TradingView S3 uses short ID (before first hyphen) as the key
            # e.g. "odrWzYjS-CHFJPY-Daily..." -> short_id = "odrWzYjS"
            short_id = tid.split("-")[0] if "-" in tid else tid
            first_char = short_id[0].lower()
            # Try multiple image sizes/formats
            urls_to_try = [
                f"{CHART_IMAGE_BASE}/{first_char}/{short_id}_big.png",
                f"{CHART_IMAGE_BASE}/{first_char}/{short_id}_mid.png",
                f"{CHART_IMAGE_BASE}/{first_char}/{short_id}_big.webp",
                f"{CHART_IMAGE_BASE}/{first_char}/{short_id}_mid.webp",
            ]

            for img_url in urls_to_try:
                try:
                    resp = await client.get(img_url)
                    if resp.status_code == 200 and len(resp.content) > 1000:
                        output_path.write_bytes(resp.content)
                        idea["screenshot_path"] = str(output_path)
                        logger.info(f"  Chart image downloaded: {tid}")
                        break
                except Exception:
                    continue

            if not idea["screenshot_path"]:
                logger.warning(f"  Chart image not found for {tid}")

    async def _scrape_comments(self, ideas: list[dict[str, Any]]) -> None:
        """Scrape comments for ideas using Playwright."""
        ideas_with_comments = [i for i in ideas if i["comments_count"] > 0 and i["idea_url"]]

        if not ideas_with_comments:
            return

        logger.info(f"Scraping comments for {len(ideas_with_comments)} ideas with Playwright...")

        try:
            urls = [(i["tradingview_id"], i["idea_url"]) for i in ideas_with_comments]
            results = await asyncio.to_thread(self._playwright_comments_sync, urls)

            for idea, comments in zip(ideas_with_comments, results):
                if comments:
                    idea["comments_json"] = json.dumps(comments)
                    logger.info(f"  Got {len(comments)} comments for {idea['tradingview_id']}")

        except Exception as e:
            logger.error(f"Playwright comments scraping failed: {e}")

    def _playwright_comments_sync(
        self, url_pairs: list[tuple[str, str]]
    ) -> list[list[dict[str, str]]]:
        """Synchronous Playwright: visit each idea page and extract comments."""
        from playwright.sync_api import sync_playwright

        all_comments = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 1080})
            page.set_default_timeout(15000)

            for tid, url in url_pairs:
                try:
                    page.goto(url, wait_until="networkidle", timeout=20000)
                    # Scroll down to trigger lazy-loaded comments
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(2000)

                    comments = self._extract_comments(page)
                    all_comments.append(comments)
                except Exception as e:
                    logger.warning(f"  Comments failed for {tid}: {e}")
                    all_comments.append([])

            browser.close()

        return all_comments

    def _extract_comments(self, page) -> list[dict[str, str]]:
        """Extract comments from the current page."""
        try:
            page.wait_for_selector("[class*='comment-']", timeout=5000)
        except Exception:
            return []

        comments = page.evaluate("""
            () => {
                const results = [];

                document.querySelectorAll('[class*="comment-"]').forEach(el => {
                    // Skip wrapper containers
                    if (el.className.includes('comments-') ||
                        el.className.includes('commentList') ||
                        el.className.includes('commentHighlight') ||
                        el.className.includes('showMore')) return;

                    const authorEl = el.querySelector('a[href*="/u/"]');
                    const bodyEl = el.querySelector('[class*="body-"]') ||
                                   el.querySelector('[class*="content-"]') ||
                                   el.querySelector('p');

                    if (bodyEl && bodyEl.textContent.trim().length > 0) {
                        results.push({
                            author: authorEl
                                ? authorEl.textContent.trim().replace(/^by\\s+/, '')
                                : 'unknown',
                            text: bodyEl.textContent.trim(),
                        });
                    }
                });

                return results;
            }
        """)

        return comments
