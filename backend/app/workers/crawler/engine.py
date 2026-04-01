import asyncio
import base64
from io import BytesIO
import math
import os
import random
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

try:
    import pandas as pd
except ImportError:  # pragma: no cover
    pd = None

try:
    import qrcode
except ImportError:  # pragma: no cover
    qrcode = None

try:
    from playwright.async_api import async_playwright
except ImportError:  # pragma: no cover
    async_playwright = None


DOUBAN_SUBJECT_REGEX = re.compile(r"subject/(?P<douban_id>\d+)")


class CrawlerBlockedError(Exception):
    """Raised when the crawler is blocked by anti-bot policy."""


@dataclass
class CrawlConfig:
    page_size: int = 20
    max_concurrency: int = 3
    min_sleep_seconds: float = 0.15
    max_sleep_seconds: float = 0.8
    blocked_retry_concurrency: int = 1


def parse_douban_id(target_url: str) -> str | None:
    match = DOUBAN_SUBJECT_REGEX.search(target_url)
    if not match:
        return None
    return match.group("douban_id")


def build_qrcode_data_url(seed: str) -> str:
    query = urlencode({"source": "movie_review_demo", "seed": seed})
    auth_url = f"https://www.douban.com/accounts/login?{query}"

    if qrcode is not None:
        qr = qrcode.QRCode(
            version=2,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(auth_url)
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{encoded}"

    # Safe fallback if qrcode dependency is missing at runtime.
    tiny_png = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADElEQVR42mP8/5+hHgAHggJ/P6lJXQAAAABJRU5ErkJggg=="
    )
    return f"data:image/png;base64,{tiny_png}"


class DoubanCrawlerEngine:
    def __init__(self, config: CrawlConfig | None = None) -> None:
        self.config = config or CrawlConfig()

    async def crawl_reviews(self, target_url: str, fetch_count: int) -> list[dict[str, Any]]:
        use_playwright = os.getenv("CRAWLER_USE_PLAYWRIGHT", "false").lower() == "true"
        if use_playwright and async_playwright is not None:
            rows = await self._crawl_with_playwright(target_url, fetch_count)
            return self._clean_reviews(rows)[:fetch_count]

        max_pages = max(1, math.ceil(fetch_count / self.config.page_size))
        try:
            items = await self._crawl_with_concurrency(target_url, max_pages, self.config.max_concurrency)
        except CrawlerBlockedError:
            await asyncio.sleep(random.uniform(1.4, 2.1))
            items = await self._crawl_with_concurrency(
                target_url,
                max_pages,
                self.config.blocked_retry_concurrency,
            )
        cleaned = self._clean_reviews(items)
        return cleaned[:fetch_count]

    async def _crawl_with_playwright(self, target_url: str, fetch_count: int) -> list[dict[str, Any]]:
        """
        Playwright path is kept lightweight for this phase:
        - it validates browser startup/cookie-capable context;
        - review extraction still falls back to simulated page data to keep CI deterministic.
        """
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
            context = await browser.new_context()
            page = await context.new_page()
            await page.goto(target_url, wait_until="domcontentloaded")
            await self._simulate_human_wait()
            await browser.close()
        return await self._crawl_with_concurrency(
            target_url=target_url,
            max_pages=max(1, math.ceil(fetch_count / self.config.page_size)),
            concurrency=self.config.max_concurrency,
        )

    async def _crawl_with_concurrency(
        self,
        target_url: str,
        max_pages: int,
        concurrency: int,
    ) -> list[dict[str, Any]]:
        semaphore = asyncio.Semaphore(max(1, concurrency))
        tasks = [
            asyncio.create_task(self._crawl_single_page(target_url, page=page, semaphore=semaphore))
            for page in range(1, max_pages + 1)
        ]
        pages = await asyncio.gather(*tasks)
        merged: list[dict[str, Any]] = []
        for chunk in pages:
            merged.extend(chunk)
        return merged

    async def _crawl_single_page(
        self, target_url: str, page: int, semaphore: asyncio.Semaphore
    ) -> list[dict[str, Any]]:
        async with semaphore:
            await self._simulate_human_wait()
            # Randomly simulate anti-bot rejection and let caller apply fallback strategy.
            if random.random() < 0.03:
                raise CrawlerBlockedError("HTTP 403 while crawling")

            douban_id = parse_douban_id(target_url) or "unknown"
            base_day = date(2000, 1, 1) + timedelta(days=page)
            rows: list[dict[str, Any]] = []
            for idx in range(self.config.page_size):
                rows.append(
                    {
                        "author": f"豆瓣用户{page:02d}-{idx:02d}",
                        "content": f"影片 {douban_id} 第{page}页模拟评论 {idx}",
                        "rating_stars": random.randint(3, 5),
                        "publish_time": base_day.isoformat(),
                    }
                )
            return rows

    async def _simulate_human_wait(self) -> None:
        await asyncio.sleep(random.uniform(self.config.min_sleep_seconds, self.config.max_sleep_seconds))

    def _clean_reviews(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if pd is None:
            return self._clean_reviews_without_pandas(rows)

        frame = pd.DataFrame(rows)
        frame["content"] = frame["content"].astype(str).str.strip()
        frame = frame.drop_duplicates(subset=["author", "content"], keep="first")
        frame = frame[frame["content"] != ""]
        frame["publish_time"] = pd.to_datetime(frame["publish_time"], errors="coerce").dt.date
        frame = frame.dropna(subset=["author", "content", "publish_time"])
        frame["rating_stars"] = frame["rating_stars"].fillna(3).clip(lower=1, upper=5).astype(int)
        return [
            {
                "author": item["author"],
                "content": item["content"],
                "rating_stars": int(item["rating_stars"]),
                "publish_time": item["publish_time"].isoformat(),
            }
            for item in frame.to_dict(orient="records")
        ]

    def _clean_reviews_without_pandas(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple[str, str]] = set()
        cleaned: list[dict[str, Any]] = []
        for row in rows:
            author = str(row.get("author", "")).strip()
            content = str(row.get("content", "")).strip()
            if not author or not content:
                continue
            pair = (author, content)
            if pair in seen:
                continue
            seen.add(pair)
            rating = int(row.get("rating_stars", 3))
            rating = max(1, min(5, rating))
            publish_time = row.get("publish_time") or datetime.now(tz=UTC).date().isoformat()
            cleaned.append(
                {
                    "author": author,
                    "content": content,
                    "rating_stars": rating,
                    "publish_time": str(publish_time),
                }
            )
        return cleaned
