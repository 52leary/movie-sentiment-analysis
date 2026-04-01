import asyncio
import base64
from io import BytesIO
import json
import math
import os
from pathlib import Path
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
RATING_STAR_REGEX = re.compile(r"allstar(?P<score>\d{2})")
DATE_REGEX = re.compile(r"(?P<date>\d{4}-\d{2}-\d{2})")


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
        self._last_movie_profile: dict[str, Any] | None = None

    async def crawl_reviews(self, target_url: str, fetch_count: int) -> list[dict[str, Any]]:
        self._last_movie_profile = None
        use_playwright = os.getenv("CRAWLER_USE_PLAYWRIGHT", "true").lower() == "true"
        allow_simulated = os.getenv("CRAWLER_ALLOW_SIMULATED", "false").lower() == "true"

        if use_playwright:
            if async_playwright is None:
                if not allow_simulated:
                    raise RuntimeError("Playwright 未安装，无法执行真实评论抓取。")
            else:
                try:
                    rows = await self._crawl_with_playwright(target_url, fetch_count)
                    cleaned = self._clean_reviews(rows)
                    if cleaned:
                        return cleaned[:fetch_count]
                except Exception as exc:
                    if not allow_simulated:
                        raise RuntimeError(f"真实抓取失败: {exc}") from exc

        if not allow_simulated:
            raise RuntimeError("当前环境禁止模拟评论，且真实抓取未成功。")

        # Explicit fallback mode for local offline troubleshooting only.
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
        page_urls = self._build_comment_page_urls(target_url=target_url, fetch_count=fetch_count)
        try:
            return await self._crawl_with_playwright_concurrency(page_urls, self.config.max_concurrency)
        except CrawlerBlockedError:
            await asyncio.sleep(random.uniform(1.4, 2.1))
            return await self._crawl_with_playwright_concurrency(
                page_urls,
                self.config.blocked_retry_concurrency,
            )

    async def fetch_movie_profile(self, target_url: str) -> dict[str, Any]:
        if async_playwright is None:
            raise RuntimeError("Playwright runtime 不可用。")

        subject_url = self._build_subject_url(target_url)
        launch_args = ["--disable-blink-features=AutomationControlled"]
        if os.getenv("PLAYWRIGHT_DOCKER_ARGS", "true").lower() == "true":
            launch_args.extend(["--no-sandbox", "--disable-dev-shm-usage"])
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=headless, args=launch_args)
            context = await browser.new_context(
                locale="zh-CN",
                user_agent=self._random_user_agent(),
                viewport={"width": 1366, "height": 900},
            )
            await self._load_cookies(context)
            page = await context.new_page()
            try:
                response = await page.goto(subject_url, wait_until="domcontentloaded", timeout=60000)
                if response is not None and response.status in {403, 429}:
                    raise CrawlerBlockedError(f"电影主页请求被拒绝: {response.status}")

                await self._simulate_human_wait()
                title = ""
                for selector in [
                    "#content h1 span",
                    "h1 span",
                    "span[property='v:itemreviewed']",
                ]:
                    title = await self._extract_text(page, selector)
                    if title:
                        break
                if not title:
                    title = (await page.title()).replace(" (豆瓣)", "").strip()
                title = title.replace("的短评", "").replace("短评", "").strip()
                if title in {"豆瓣", "豆瓣电影"}:
                    title = ""

                poster_url = ""
                for selector in ["#mainpic img", ".aside img", ".article .aside img"]:
                    node = await page.query_selector(selector)
                    if node is None:
                        continue
                    value = await page.eval_on_selector(
                        selector,
                        "el => el?.getAttribute('src') || el?.getAttribute('data-src') || ''",
                    )
                    if value:
                        poster_url = str(value).strip()
                        break

                rating_text = await self._extract_text(
                    page,
                    "strong[property='v:average']",
                )
                rating = float(rating_text) if rating_text and rating_text != "暂无评分" else None
                return {
                    "title": title.strip(),
                    "poster_url": poster_url or None,
                    "rating": rating,
                }
            finally:
                await page.close()
                await context.close()
                await browser.close()

    def _build_subject_url(self, target_url: str) -> str:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("无法从目标链接中识别豆瓣电影 ID")
        return f"https://movie.douban.com/subject/{douban_id}/"

    async def _crawl_with_playwright_concurrency(
        self,
        page_urls: list[str],
        concurrency: int,
    ) -> list[dict[str, Any]]:
        if async_playwright is None:
            raise RuntimeError("Playwright runtime 不可用。")

        launch_args = ["--disable-blink-features=AutomationControlled"]
        if os.getenv("PLAYWRIGHT_DOCKER_ARGS", "true").lower() == "true":
            launch_args.extend(["--no-sandbox", "--disable-dev-shm-usage"])
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=headless, args=launch_args)
            context = await browser.new_context(
                locale="zh-CN",
                user_agent=self._random_user_agent(),
                viewport={"width": 1366, "height": 900},
            )
            await self._load_cookies(context)
            semaphore = asyncio.Semaphore(max(1, concurrency))
            tasks = [
                asyncio.create_task(self._crawl_real_page(context=context, page_url=url, semaphore=semaphore))
                for url in page_urls
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            await context.close()
            await browser.close()

        all_rows: list[dict[str, Any]] = []
        blocked_count = 0
        for item in results:
            if isinstance(item, CrawlerBlockedError):
                blocked_count += 1
                continue
            if isinstance(item, Exception):
                continue
            all_rows.extend(item)

        if blocked_count == len(results) and blocked_count > 0:
            raise CrawlerBlockedError("评论页全部被风控拦截")
        return all_rows

    async def _crawl_real_page(self, context: Any, page_url: str, semaphore: asyncio.Semaphore) -> list[dict[str, Any]]:
        async with semaphore:
            page = await context.new_page()
            try:
                response = await page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                status_code = response.status if response is not None else 200
                if status_code in {403, 429}:
                    raise CrawlerBlockedError(f"评论页请求被拒绝: {status_code}")

                await self._simulate_human_scroll(page)
                await self._simulate_human_wait()
                await page.wait_for_selector("div.comment-item", timeout=15000)
                if self._last_movie_profile is None:
                    profile = await self._extract_profile_from_comment_page(page)
                    if profile:
                        self._last_movie_profile = profile

                rows = await page.eval_on_selector_all(
                    "div.comment-item",
                    """
                    (nodes) => nodes.map((node) => {
                      const author = node.querySelector(".comment-info a")?.textContent?.trim() || "";
                      const content =
                        node.querySelector(".comment p span.short")?.textContent?.trim() ||
                        node.querySelector(".comment p span")?.textContent?.trim() ||
                        "";
                      const ratingClass = Array.from(node.querySelectorAll(".comment-info span"))
                        .map((it) => it.className || "")
                        .find((cls) => cls.includes("allstar")) || "";
                      const publishTimeNode = node.querySelector(".comment-info .comment-time");
                      const publishTime = publishTimeNode?.getAttribute("title") || publishTimeNode?.textContent || "";
                      return { author, content, rating_class: ratingClass, publish_time: publishTime };
                    })
                    """,
                )

                normalized = [self._normalize_review_row(row) for row in rows]
                return [row for row in normalized if row is not None]
            finally:
                await page.close()

    async def _extract_profile_from_comment_page(self, page: Any) -> dict[str, Any] | None:
        heading = await self._extract_text(page, "#content h1")
        title = heading.replace("的短评", "").strip() if heading else ""
        if not title:
            page_title = (await page.title()).replace(" (豆瓣)", "").strip()
            title = page_title.replace("的短评", "").strip()
        if title in {"豆瓣", "豆瓣电影"}:
            title = ""

        poster_url = ""
        for selector in ["#content .aside .pic img", "#content .aside img", ".aside .pic a img"]:
            node = await page.query_selector(selector)
            if node is None:
                continue
            value = await page.eval_on_selector(
                selector,
                "el => el?.getAttribute('src') || el?.getAttribute('data-src') || ''",
            )
            if value:
                poster_url = str(value).strip()
                break

        rating_text = await self._extract_text(page, "strong[property='v:average']")
        rating = float(rating_text) if rating_text and rating_text != "暂无评分" else None
        if not title and not poster_url and rating is None:
            return None
        return {
            "title": title,
            "poster_url": poster_url or None,
            "rating": rating,
        }

    def _normalize_review_row(self, row: dict[str, Any]) -> dict[str, Any] | None:
        author = str(row.get("author", "")).strip()
        content = str(row.get("content", "")).strip()
        if not author or not content:
            return None
        publish_time = self._normalize_publish_date(str(row.get("publish_time", "")))
        return {
            "author": author,
            "content": content,
            "rating_stars": self._extract_rating_stars(str(row.get("rating_class", ""))),
            "publish_time": publish_time,
        }

    def _extract_rating_stars(self, class_name: str) -> int | None:
        matched = RATING_STAR_REGEX.search(class_name)
        if not matched:
            return None
        return int(matched.group("score")) // 10

    def _normalize_publish_date(self, value: str) -> str:
        matched = DATE_REGEX.search(value)
        if matched:
            return matched.group("date")
        return datetime.now(tz=UTC).date().isoformat()

    def _build_comment_page_urls(self, target_url: str, fetch_count: int) -> list[str]:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("无法从目标链接中识别豆瓣电影 ID")
        pages = max(1, math.ceil(fetch_count / self.config.page_size))
        return [
            f"https://movie.douban.com/subject/{douban_id}/comments?start={(page - 1) * self.config.page_size}&limit={self.config.page_size}&status=P&sort=new_score"
            for page in range(1, pages + 1)
        ]

    async def _simulate_human_scroll(self, page: Any) -> None:
        await page.evaluate(
            """
            async () => {
              const target = Math.floor(window.innerHeight * (1.2 + Math.random() * 1.8));
              let moved = 0;
              while (moved < target) {
                const step = 90 + Math.random() * 220;
                window.scrollBy(0, step);
                moved += step;
                await new Promise((resolve) => setTimeout(resolve, 80 + Math.random() * 220));
              }
            }
            """
        )

    async def _load_cookies(self, context: Any) -> None:
        cookie_file = Path(os.getenv("CRAWLER_COOKIE_FILE", "/app/runtime/crawler_cookie.json"))
        if not cookie_file.exists():
            return
        try:
            payload = json.loads(cookie_file.read_text(encoding="utf-8"))
        except Exception:
            return
        cookies = payload.get("cookies") if isinstance(payload, dict) else None
        if isinstance(cookies, list) and cookies:
            await context.add_cookies(cookies)

    async def _extract_text(self, page: Any, selector: str) -> str:
        node = await page.query_selector(selector)
        if node is None:
            return ""
        text = await node.text_content()
        return str(text or "").strip()

    def _random_user_agent(self) -> str:
        candidates = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        ]
        return random.choice(candidates)

    @property
    def last_movie_profile(self) -> dict[str, Any] | None:
        return self._last_movie_profile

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
        if not rows:
            return []

        if pd is None:
            return self._clean_reviews_without_pandas(rows)

        frame = pd.DataFrame(rows)
        required_cols = {"author", "content", "publish_time"}
        if not required_cols.issubset(set(frame.columns)):
            return []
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
