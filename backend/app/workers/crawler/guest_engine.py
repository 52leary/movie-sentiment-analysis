import asyncio
import logging
import os
import random
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.workers.crawler.engine import parse_douban_id

try:
    from playwright.async_api import async_playwright
except ImportError:  # pragma: no cover
    async_playwright = None


RATING_STAR_REGEX = re.compile(r"allstar(?P<score>\d{2})")
DATE_REGEX = re.compile(r"(?P<date>\d{4}-\d{2}-\d{2})")
DATETIME_REGEX = re.compile(r"(?P<datetime>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)")
NUMBER_REGEX = re.compile(r"(?P<number>\d+)")
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
logger = logging.getLogger(__name__)

GUEST_BUCKETS: tuple[tuple[str, str], ...] = (
    ("h", "好评"),
    ("m", "一般"),
    ("l", "差评"),
)


class GuestSpiderConfigError(RuntimeError):
    """Raised when guest spider runtime configuration is incomplete."""


class GuestSpiderBlockedError(RuntimeError):
    """Raised when Douban blocks guest tunnel requests."""


@dataclass
class GuestCommentPageRequest:
    page_url: str
    bucket_code: str
    bucket_label: str
    start_offset: int


@dataclass
class GuestCrawlResult:
    rows: list[dict[str, Any]]
    target_count: int
    processed_reviews: int
    inserted_count: int
    failed_pages: int
    bucket_progress: list[dict[str, Any]]
    movie_profile: dict[str, Any]


class GuestTunnelCrawlerEngine:
    def __init__(self) -> None:
        self.pages_per_bucket = max(1, int(settings.guest_spider_pages_per_bucket or 5))
        self.page_size = max(1, int(settings.guest_spider_page_size or 20))
        self._last_movie_profile: dict[str, Any] | None = None

    def build_fixed_page_requests(self, target_url: str) -> list[GuestCommentPageRequest]:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("target_url must contain /subject/<douban_id>/")

        requests: list[GuestCommentPageRequest] = []
        for bucket_code, bucket_label in GUEST_BUCKETS:
            for page_index in range(self.pages_per_bucket):
                start_offset = page_index * self.page_size
                page_url = (
                    "https://movie.douban.com/subject/"
                    f"{douban_id}/comments?start={start_offset}&limit={self.page_size}"
                    f"&status=P&sort=new_score&percent_type={bucket_code}"
                )
                requests.append(
                    GuestCommentPageRequest(
                        page_url=page_url,
                        bucket_code=bucket_code,
                        bucket_label=bucket_label,
                        start_offset=start_offset,
                    )
                )
        return requests

    async def crawl_fixed_guest_batch(self, target_url: str) -> GuestCrawlResult:
        if not settings.guest_spider_use_playwright:
            raise GuestSpiderConfigError("免登录代理爬虫要求 GUEST_SPIDER_USE_PLAYWRIGHT=true。")
        if async_playwright is None:
            raise RuntimeError("Playwright 未安装，无法执行免登录代理抓取。")

        requests = self.build_fixed_page_requests(target_url)
        proxy = self._build_proxy_settings()
        self._last_movie_profile = None
        rows: list[dict[str, Any]] = []
        failed_pages = 0
        bucket_finished = {code: 0 for code, _label in GUEST_BUCKETS}

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=self._headless_enabled(),
                proxy=proxy,
                args=self._launch_args(),
            )
            context = await browser.new_context(
                locale="zh-CN",
                user_agent=self._random_user_agent(),
                viewport={"width": 1366, "height": 900},
            )
            try:
                for request in requests:
                    page = await context.new_page()
                    try:
                        page_rows = await self._crawl_page(page, request)
                        rows.extend(page_rows)
                        bucket_finished[request.bucket_code] += 1
                    except Exception as exc:
                        failed_pages += 1
                        logger.warning(
                            "guest tunnel page crawl failed: bucket=%s start=%s error=%s",
                            request.bucket_code,
                            request.start_offset,
                            exc,
                        )
                    finally:
                        try:
                            await page.close()
                        except Exception:
                            pass
            finally:
                try:
                    await context.close()
                except Exception:
                    pass
                await browser.close()

        cleaned_rows = self._clean_reviews(rows)
        bucket_progress = [
            {
                "code": code,
                "label": label,
                "requested_pages": self.pages_per_bucket,
                "finished_pages": bucket_finished.get(code, 0),
            }
            for code, label in GUEST_BUCKETS
        ]
        target_count = len(requests) * self.page_size
        return GuestCrawlResult(
            rows=cleaned_rows,
            target_count=target_count,
            processed_reviews=len(cleaned_rows),
            inserted_count=0,
            failed_pages=failed_pages,
            bucket_progress=bucket_progress,
            movie_profile=self._last_movie_profile or {},
        )

    async def probe_proxy_connectivity(self, probe_url: str = "https://httpbin.org/ip") -> dict[str, Any]:
        if async_playwright is None:
            raise RuntimeError("Playwright 未安装，无法执行代理连通性探测。")

        proxy = self._build_proxy_settings()
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=self._headless_enabled(),
                proxy=proxy,
                args=self._launch_args(),
            )
            context = await browser.new_context(
                locale="zh-CN",
                user_agent=self._random_user_agent(),
                viewport={"width": 1366, "height": 900},
            )
            page = await context.new_page()
            try:
                response = await page.goto(probe_url, wait_until="commit", timeout=20000)
                body_preview = ""
                try:
                    await page.wait_for_timeout(2000)
                    body_preview = (await page.text_content("body") or "").strip()[:300]
                except Exception:
                    body_preview = ""
                return {
                    "probe_url": probe_url,
                    "status": response.status if response is not None else None,
                    "final_url": page.url,
                    "body_preview": body_preview,
                }
            finally:
                await page.close()
                await context.close()
                await browser.close()

    async def fetch_movie_profile(self, target_url: str) -> dict[str, Any]:
        if async_playwright is None:
            raise RuntimeError("Playwright runtime 不可用。")

        proxy = self._build_proxy_settings()
        subject_url = self._build_subject_url(target_url)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=self._headless_enabled(),
                proxy=proxy,
                args=self._launch_args(),
            )
            context = await browser.new_context(
                locale="zh-CN",
                user_agent=self._random_user_agent(),
                viewport={"width": 1366, "height": 900},
            )
            page = await context.new_page()
            try:
                response = await page.goto(subject_url, wait_until="domcontentloaded", timeout=90000)
                status_code = response.status if response is not None else 200
                if status_code == 407:
                    raise GuestSpiderConfigError("代理认证失败，隧道返回 407 Proxy Authentication Required。")
                if status_code in {403, 418, 429}:
                    raise GuestSpiderBlockedError(f"免登录代理访问电影主页被拒绝: {status_code}")
                await self._wait_for_page_barriers(page, subject_url)
                await self._simulate_human_wait()
                profile = await self._extract_profile_from_page(page)
                if not any(profile.values()):
                    raise RuntimeError("免登录代理未能从电影主页提取电影信息。")
                self._last_movie_profile = profile
                return profile
            finally:
                await page.close()
                await context.close()
                await browser.close()

    async def _crawl_page(self, page: Any, request: GuestCommentPageRequest) -> list[dict[str, Any]]:
        response = await page.goto(request.page_url, wait_until="domcontentloaded", timeout=90000)
        status_code = response.status if response is not None else 200
        if status_code == 407:
            raise GuestSpiderConfigError("代理认证失败，隧道返回 407 Proxy Authentication Required。")
        if status_code in {403, 418, 429}:
            raise GuestSpiderBlockedError(f"免登录代理评论页请求被拒绝: {status_code}")

        await self._wait_for_page_barriers(page, request.page_url)
        await self._simulate_human_scroll(page)
        await self._simulate_human_wait()
        try:
            await page.wait_for_selector("div.comment-item", timeout=15000)
        except Exception as exc:
            block_reason = await self._extract_block_reason(page)
            if block_reason:
                raise GuestSpiderBlockedError(block_reason) from exc
            raise

        if self._last_movie_profile is None:
            self._last_movie_profile = await self._extract_profile_from_page(page)

        rows = await page.eval_on_selector_all(
            "div.comment-item",
            """
            (nodes, bucketCode) => nodes.map((node) => {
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
              const usefulText =
                node.querySelector(".comment-vote .votes")?.textContent?.trim() ||
                node.querySelector(".comment-vote")?.textContent?.trim() ||
                "";
              return {
                author,
                content,
                rating_class: ratingClass,
                publish_time: publishTime,
                useful_text: usefulText,
                comment_bucket: bucketCode
              };
            })
            """,
            request.bucket_code,
        )

        normalized = [self._normalize_review_row(row) for row in rows]
        return [row for row in normalized if row is not None]

    def _build_proxy_settings(self) -> dict[str, str]:
        server = str(settings.guest_spider_proxy_server or "").strip()
        username = str(settings.guest_spider_proxy_username or "").strip()
        password = str(settings.guest_spider_proxy_password or "").strip()
        if not server or not username or not password:
            raise GuestSpiderConfigError(
                "缺少免登录代理配置，请设置 GUEST_SPIDER_PROXY_SERVER / USERNAME / PASSWORD。"
            )
        return {"server": server, "username": username, "password": password}

    def _build_subject_url(self, target_url: str) -> str:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("target_url must contain /subject/<douban_id>/")
        return f"https://movie.douban.com/subject/{douban_id}/"

    def _launch_args(self) -> list[str]:
        launch_args = ["--disable-blink-features=AutomationControlled"]
        if str(getattr(settings, "testing", False)).lower() != "true" and self._docker_args_enabled():
            launch_args.extend(["--no-sandbox", "--disable-dev-shm-usage"])
        return launch_args

    def _headless_enabled(self) -> bool:
        return str(os.getenv("PLAYWRIGHT_HEADLESS", "true")).lower() == "true"

    def _docker_args_enabled(self) -> bool:
        return str(os.getenv("PLAYWRIGHT_DOCKER_ARGS", "true")).lower() == "true"

    async def _extract_profile_from_page(self, page: Any) -> dict[str, Any]:
        heading = await self._extract_text(page, "#content h1")
        title = heading.replace("的短评", "").strip() if heading else ""
        if not title:
            page_title = (await page.title()).replace(" (豆瓣)", "").strip()
            title = page_title.replace("的短评", "").strip()
        if title in {"豆瓣", "豆瓣电影"}:
            title = ""

        poster_url = ""
        for selector in ["#mainpic img", "#content .aside img", ".aside .pic a img"]:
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
        return {
            "title": title,
            "poster_url": poster_url or None,
            "rating": rating,
        }

    async def _extract_text(self, page: Any, selector: str) -> str:
        node = await page.query_selector(selector)
        if node is None:
            return ""
        text = await node.text_content()
        return str(text or "").strip()

    async def _simulate_human_scroll(self, page: Any) -> None:
        await page.evaluate(
            """
            async () => {
              const target = Math.floor(window.innerHeight * (1.1 + Math.random() * 1.6));
              let moved = 0;
              while (moved < target) {
                const step = 90 + Math.random() * 220;
                window.scrollBy(0, step);
                moved += step;
                await new Promise((resolve) => setTimeout(resolve, 90 + Math.random() * 240));
              }
            }
            """
        )

    async def _simulate_human_wait(self) -> None:
        await asyncio.sleep(random.uniform(0.45, 1.15))

    async def _read_page_text(self, page: Any) -> str:
        try:
            body_text = await page.text_content("body")
        except Exception:
            body_text = ""
        return str(body_text or "").strip()

    async def _read_page_title(self, page: Any) -> str:
        try:
            title = await page.title()
        except Exception:
            title = ""
        return str(title or "").strip()

    async def _wait_for_page_barriers(self, page: Any, source_url: str, timeout_ms: int = 20000) -> None:
        deadline = asyncio.get_running_loop().time() + max(timeout_ms, 1000) / 1000
        while True:
            final_url = str(getattr(page, "url", "") or "")
            block_reason = await self._extract_block_reason(page)
            if block_reason and not self._looks_like_security_wait_url(final_url):
                raise GuestSpiderBlockedError(block_reason)
            if not self._looks_like_security_wait_url(final_url):
                return
            if asyncio.get_running_loop().time() >= deadline:
                raise GuestSpiderBlockedError(
                    f"免登录代理在安全检查页等待超时: {source_url}"
                )
            await page.wait_for_timeout(1000)

    async def _extract_block_reason(self, page: Any) -> str | None:
        current_url = str(getattr(page, "url", "") or "")
        title = await self._read_page_title(page)
        normalized = await self._read_page_text(page)
        if self._looks_like_sorry_page(current_url, title):
            if "Please login" in normalized:
                return "免登录代理链路被豆瓣要求登录，当前评论页不可直接访问。"
            return "免登录代理链路被豆瓣安全页拦截。"
        if "Please login" in normalized:
            return "免登录代理链路被豆瓣要求登录，当前评论页不可直接访问。"
        markers = (
            "操作过于频繁",
            "安全验证",
            "异常请求",
            "禁止访问",
            "稍后再试",
            "你的账号存在安全隐患",
            "请在常用设备上使用",
            "短信登录验证",
        )
        matched = next((marker for marker in markers if marker in normalized), None)
        if matched:
            return matched
        if self._looks_like_blocked_title(title):
            return title
        return None

    def _looks_like_sorry_page(self, page_url: str, title: str) -> bool:
        normalized_url = str(page_url or "").lower()
        return "www.douban.com/misc/sorry" in normalized_url or self._looks_like_blocked_title(title)

    def _looks_like_blocked_title(self, title: str) -> bool:
        normalized = str(title or "").strip().lower()
        return normalized in {"禁止访问", "访问受限"} or "access denied" in normalized

    def _looks_like_security_wait_url(self, page_url: str) -> bool:
        normalized_url = str(page_url or "").lower()
        return normalized_url.startswith("https://sec.douban.com/c")

    def _normalize_review_row(self, row: dict[str, Any]) -> dict[str, Any] | None:
        author = str(row.get("author", "")).strip()
        content = str(row.get("content", "")).strip()
        if not author or not content:
            return None

        publish_time_raw = str(row.get("publish_time", "")).strip()
        publish_datetime = self._normalize_publish_datetime(publish_time_raw)
        publish_time = self._normalize_publish_date(publish_time_raw, publish_datetime)
        return {
            "author": author,
            "content": content,
            "rating_stars": self._extract_rating_stars(str(row.get("rating_class", ""))),
            "useful_count": self._extract_useful_count(row.get("useful_text")),
            "publish_time": publish_time,
            "publish_datetime": publish_datetime,
            "publish_time_raw": publish_time_raw or publish_time,
            "comment_bucket": str(row.get("comment_bucket") or "").strip() or None,
            "crawler_source": "guest_tunnel",
        }

    def _extract_rating_stars(self, class_name: str) -> int | None:
        matched = RATING_STAR_REGEX.search(class_name)
        if not matched:
            return None
        return int(matched.group("score")) // 10

    def _extract_useful_count(self, value: Any) -> int:
        matched = NUMBER_REGEX.search(str(value or ""))
        if not matched:
            return 0
        return int(matched.group("number"))

    def _normalize_publish_datetime(self, value: str) -> str | None:
        matched = DATETIME_REGEX.search(str(value or ""))
        if not matched:
            return None
        raw_datetime = matched.group("datetime").replace("T", " ")
        datetime_format = "%Y-%m-%d %H:%M:%S" if raw_datetime.count(":") == 2 else "%Y-%m-%d %H:%M"
        parsed = datetime.strptime(raw_datetime, datetime_format).replace(tzinfo=SHANGHAI_TZ)
        return parsed.replace(tzinfo=None).isoformat(timespec="seconds")

    def _normalize_publish_date(self, value: str, publish_datetime: str | None = None) -> str:
        if publish_datetime:
            return publish_datetime[:10]
        matched = DATE_REGEX.search(str(value or ""))
        if matched:
            return matched.group("date")
        return datetime.now(tz=UTC).date().isoformat()

    def _clean_reviews(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple[str, str, str, int | None, str | None]] = set()
        cleaned: list[dict[str, Any]] = []
        for row in rows:
            author = str(row.get("author") or "").strip()
            content = str(row.get("content") or "").strip()
            if not author or not content:
                continue
            publish_time = str(row.get("publish_time") or datetime.now(tz=UTC).date().isoformat())
            publish_datetime = str(row.get("publish_datetime") or "").strip() or None
            rating_value = row.get("rating_stars")
            rating = int(rating_value) if rating_value is not None else None
            if rating is not None:
                rating = max(1, min(5, rating))
            bucket = str(row.get("comment_bucket") or "").strip() or None
            fingerprint = (author, content, publish_datetime or publish_time, rating, bucket)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            cleaned.append(
                {
                    "author": author,
                    "content": content,
                    "rating_stars": rating,
                    "useful_count": max(0, int(row.get("useful_count") or 0)),
                    "publish_time": publish_time,
                    "publish_datetime": publish_datetime,
                    "publish_time_raw": str(row.get("publish_time_raw") or publish_time).strip(),
                    "comment_bucket": bucket,
                    "crawler_source": str(row.get("crawler_source") or "guest_tunnel"),
                }
            )
        return cleaned

    def _random_user_agent(self) -> str:
        candidates = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        ]
        return random.choice(candidates)
