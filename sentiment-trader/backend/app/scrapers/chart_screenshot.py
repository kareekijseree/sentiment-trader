import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SCREENSHOT_DIR = Path("screenshots")


class ChartScreenshotCapture:
    """Capture chart screenshots using Playwright."""

    async def capture(self, url: str, idea_id: str) -> str | None:
        """Capture a screenshot of a TradingView chart URL."""
        if not url:
            return None

        SCREENSHOT_DIR.mkdir(exist_ok=True)
        output_path = SCREENSHOT_DIR / f"{idea_id}.png"

        if output_path.exists():
            return str(output_path)

        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page(viewport={"width": 1280, "height": 800})
                await page.goto(url, wait_until="networkidle", timeout=30000)
                await page.screenshot(path=str(output_path), full_page=False)
                await browser.close()

            logger.info(f"Screenshot saved: {output_path}")
            return str(output_path)

        except Exception as e:
            logger.error(f"Screenshot capture failed for {url}: {e}")
            return None
