import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


class CommentsScraper:
    """Scrape comments from TradingView ideas using Playwright."""

    async def scrape(self, idea_url: str) -> list[dict[str, Any]]:
        """Scrape comments from a TradingView idea page."""
        if not idea_url:
            return []

        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(idea_url, wait_until="networkidle", timeout=30000)

                # Wait for comments to load
                await page.wait_for_selector(".tv-comment", timeout=10000)

                comments = await page.evaluate("""
                    () => {
                        const comments = document.querySelectorAll('.tv-comment');
                        return Array.from(comments).map(c => ({
                            author: c.querySelector('.tv-comment__user-name')?.textContent?.trim() || '',
                            text: c.querySelector('.tv-comment__text')?.textContent?.trim() || '',
                            likes: parseInt(c.querySelector('.tv-comment__likes-count')?.textContent || '0'),
                        }));
                    }
                """)

                await browser.close()
                return comments

        except Exception as e:
            logger.error(f"Comments scraping failed for {idea_url}: {e}")
            return []
