import asyncio
import base64
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import random
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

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
DATETIME_REGEX = re.compile(r"(?P<datetime>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)")
NUMBER_REGEX = re.compile(r"(?P<number>\d+)")
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
logger = logging.getLogger(__name__)


class CrawlerBlockedError(Exception):
    """Raised when the crawler is blocked by anti-bot policy."""


@dataclass
class CrawlConfig:
    page_size: int = 20
    max_concurrency: int = 2
    min_sleep_seconds: float = 0.45
    max_sleep_seconds: float = 1.25
    blocked_retry_concurrency: int = 1


@dataclass
class CommentPageRequest:
    page_url: str
    start_offset: int


@dataclass
class CrawlPageOutcome:
    start_offset: int
    rows: list[dict[str, Any]]
    error: str | None = None
    blocked: bool = False


@dataclass
class CrawlBatchResult:
    rows: list[dict[str, Any]]
    requested_count: int
    start_offset: int
    next_start_offset: int
    page_count: int
    successful_pages: int
    failed_pages: int
    exhausted: bool = False


@dataclass
class AuthBrowserSession:
    playwright_manager: Any
    browser: Any
    context: Any
    page: Any
    qrcode_data: str
    warning: str | None = None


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

    tiny_png = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADElEQVR42mP8/5+hHgAHggJ/P6lJXQAAAABJRU5ErkJggg=="
    )
    return f"data:image/png;base64,{tiny_png}"


class DoubanCrawlerEngine:
    def __init__(self, config: CrawlConfig | None = None) -> None:
        self.config = config or CrawlConfig()
        self._last_movie_profile: dict[str, Any] | None = None

    async def crawl_reviews(
        self,
        target_url: str,
        fetch_count: int,
        start_offset: int = 0,
    ) -> list[dict[str, Any]]:
        result = await self.crawl_review_batch(
            target_url=target_url,
            fetch_count=fetch_count,
            start_offset=start_offset,
        )
        return result.rows[:fetch_count]

    async def crawl_review_batch(
        self,
        target_url: str,
        fetch_count: int,
        start_offset: int = 0,
        concurrency: int | None = None,
    ) -> CrawlBatchResult:
        self._last_movie_profile = None
        use_playwright = os.getenv("CRAWLER_USE_PLAYWRIGHT", "true").lower() == "true"
        allow_simulated = os.getenv("CRAWLER_ALLOW_SIMULATED", "false").lower() == "true"
        page_requests = self._build_comment_page_requests(target_url, fetch_count, start_offset)
        batch_concurrency = max(1, concurrency or self.config.max_concurrency)

        if use_playwright:
            if async_playwright is None:
                if not allow_simulated:
                    raise RuntimeError("Playwright 未安装，无法执行真实评论抓取。")
            else:
                outcomes = await self._crawl_with_playwright_batch(
                    page_requests,
                    batch_concurrency,
                    use_cookies=True,
                )
                if self._all_blocked(outcomes):
                    logger.warning("authenticated review crawl blocked for %s", target_url)
                result = self._build_batch_result(outcomes, fetch_count, start_offset)
                if result.rows or result.next_start_offset > start_offset or allow_simulated:
                    return result
                raise RuntimeError("真实抓取失败，未获取到任何可推进的评论页。")

        if not allow_simulated:
            raise RuntimeError("当前环境禁止模拟评论，且真实抓取未成功。")

        outcomes = await self._crawl_with_simulated_batch(target_url, page_requests, batch_concurrency)
        if self._all_blocked(outcomes):
            await asyncio.sleep(random.uniform(1.4, 2.1))
            outcomes = await self._crawl_with_simulated_batch(
                target_url,
                page_requests,
                self.config.blocked_retry_concurrency,
            )
        return self._build_batch_result(outcomes, fetch_count, start_offset)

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

                rating_text = await self._extract_text(page, "strong[property='v:average']")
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

    async def start_auth_session(self) -> AuthBrowserSession:
        if async_playwright is None:
            raise RuntimeError("Playwright runtime 不可用，无法启动扫码认证。")

        launch_args = ["--disable-blink-features=AutomationControlled"]
        if os.getenv("PLAYWRIGHT_DOCKER_ARGS", "true").lower() == "true":
            launch_args.extend(["--no-sandbox", "--disable-dev-shm-usage"])
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"

        playwright_manager = async_playwright()
        try:
            playwright = await playwright_manager.__aenter__()
            browser = await playwright.chromium.launch(headless=headless, args=launch_args)
            context = await browser.new_context(
                locale="zh-CN",
                user_agent=self._random_user_agent(),
                viewport={"width": 1366, "height": 900},
            )
            page = await context.new_page()
            response = await page.goto(
                "https://accounts.douban.com/passport/login_popup?login_source=anony",
                wait_until="domcontentloaded",
                timeout=60000,
            )
            if response is not None and response.status in {403, 418, 429}:
                raise CrawlerBlockedError(f"扫码登录页请求被拒绝: {response.status}")
            try:
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass
            await self._simulate_human_wait()
            await self._activate_desktop_qrcode_login(page)
            qrcode_data = await self._extract_auth_qrcode(page)
            block_reason = await self._extract_block_reason(page)
            if not qrcode_data:
                page_state = await self.detect_auth_page_state(page)
                if page_state == "FAILED":
                    raise CrawlerBlockedError(
                        block_reason or "豆瓣登录页当前返回风控或异常页面，暂时无法获取二维码。"
                    )
                raise RuntimeError("未能从豆瓣登录页提取扫码二维码，请确认页面已正常加载且未触发风控。")
            return AuthBrowserSession(
                playwright_manager=playwright_manager,
                browser=browser,
                context=context,
                page=page,
                qrcode_data=qrcode_data,
                warning=block_reason,
            )
        except Exception as exc:
            if "Executable doesn't exist" in str(exc):
                raise RuntimeError(
                    "Playwright 浏览器未安装，请先执行 `playwright install chromium`。"
                ) from exc
            await playwright_manager.__aexit__(None, None, None)
            raise

    async def close_auth_session(self, session: AuthBrowserSession) -> None:
        try:
            await session.page.close()
        except Exception:
            pass
        try:
            await session.context.close()
        except Exception:
            pass
        try:
            await session.browser.close()
        except Exception:
            pass
        try:
            await session.playwright_manager.__aexit__(None, None, None)
        except Exception:
            pass

    async def extract_context_cookies(self, context: Any) -> list[dict[str, Any]]:
        cookies = await context.cookies()
        if not isinstance(cookies, list):
            return []
        return cookies

    async def detect_auth_page_state(self, page: Any) -> str | None:
        normalized = await self._read_page_text(page)
        if not normalized:
            return None
        if "二维码已失效" in normalized or "二维码失效" in normalized:
            return "EXPIRED"
        if await self._has_visible_auth_qrcode(page):
            return None
        if self._is_blocked_page_text(normalized):
            return "FAILED"
        return None

    async def validate_cookies(self, cookies: list[dict[str, Any]]) -> dict[str, Any]:
        if not cookies:
            return {"status": "INVALID", "message": "未检测到可用 cookies。"}
        prepared_cookies = self._prepare_cookies_for_context(cookies)
        if not prepared_cookies:
            return {"status": "INVALID", "message": "当前 cookies 格式不完整，请重新扫码登录。"}
        if async_playwright is None:
            return {"status": "INVALID", "message": "Playwright runtime 不可用，无法校验 cookies。"}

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
            page = await context.new_page()
            try:
                await context.add_cookies(prepared_cookies)
                response = await page.goto("https://www.douban.com/", wait_until="domcontentloaded", timeout=60000)
                if response is not None and response.status in {403, 429}:
                    return {"status": "FAILED", "message": f"登录态校验被豆瓣拒绝: {response.status}"}
                await self._simulate_human_wait()
                if self._looks_like_authorized_cookie_set(prepared_cookies) and await self._page_looks_authenticated(page):
                    return {"status": "AUTHORIZED", "message": "豆瓣登录态有效。"}
                page_state = await self.detect_auth_page_state(page)
                if page_state == "FAILED":
                    block_reason = await self._extract_block_reason(page)
                    return {
                        "status": "FAILED",
                        "message": block_reason or "豆瓣登录页返回异常状态，请重新扫码。",
                    }
                return {"status": "INVALID", "message": "当前 cookies 已失效，请重新扫码登录。"}
            finally:
                await page.close()
                await context.close()
                await browser.close()

    def _build_subject_url(self, target_url: str) -> str:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("无法从目标链接中识别豆瓣电影 ID")
        return f"https://movie.douban.com/subject/{douban_id}/"

    async def _extract_auth_qrcode(self, page: Any) -> str:
        candidate_selectors = [
            "canvas",
            "[class*='qr'] canvas",
            "[id*='qr'] canvas",
            "img[src*='qr']",
            "[class*='qr'] img",
            "[id*='qr'] img",
            "[style*='data:image']",
            "[style*='base64']",
            "[class*='qr']",
            "[id*='qr']",
            "img",
        ]
        roots = [page]
        try:
            roots.extend(frame for frame in page.frames if frame != page.main_frame)
        except Exception:
            pass

        for root in roots:
            data_url = await self._extract_auth_qrcode_from_root(root, candidate_selectors)
            if data_url:
                return data_url
        return ""

    async def _has_visible_auth_qrcode(self, page: Any) -> bool:
        selectors = [
            ".account-qr-scan img",
            ".account-qr-scan canvas",
            ".account-qr-code img",
            ".account-qr-code canvas",
            "[class*='qr'] img",
            "[class*='qr'] canvas",
        ]
        for selector in selectors:
            try:
                node = await page.query_selector(selector)
            except Exception:
                node = None
            if node is None:
                continue
            try:
                visible = await node.evaluate(
                    """
                    (el) => {
                      const rect = el.getBoundingClientRect();
                      return rect.width >= 100 && rect.height >= 100;
                    }
                    """
                )
            except Exception:
                visible = False
            if visible:
                return True
        return False

    async def _activate_desktop_qrcode_login(self, page: Any) -> None:
        quick_selectors = [
            "a.quick.icon-switch",
            ".account-tab-switch .quick",
            ".account-tab-scan",
        ]
        for selector in quick_selectors:
            try:
                await page.evaluate(
                    """
                    (sel) => {
                      const el = document.querySelector(sel);
                      if (el) {
                        el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                      }
                    }
                    """,
                    selector,
                )
                await page.wait_for_timeout(1200)
                qr_node = await page.query_selector(".account-qr-scan img, .account-qr-scan canvas, .account-qr-scan")
                if qr_node is not None:
                    return
            except Exception:
                continue

    async def _extract_auth_qrcode_from_root(self, root: Any, candidate_selectors: list[str]) -> str:
        for selector in candidate_selectors:
            try:
                nodes = await root.query_selector_all(selector)
            except Exception:
                nodes = []
            for node in nodes[:5]:
                data_url = await self._extract_qrcode_from_node(root, node)
                if data_url:
                    return data_url
        return ""

    async def _extract_qrcode_from_node(self, root: Any, node: Any) -> str:
        try:
            tag_name = await node.evaluate("el => el.tagName.toLowerCase()")
        except Exception:
            tag_name = ""

        if tag_name == "canvas":
            try:
                data_url = await node.evaluate("el => el.toDataURL('image/png')")
                if str(data_url or "").startswith("data:image"):
                    return str(data_url)
            except Exception:
                pass

        try:
            src = await node.evaluate(
                "el => el.getAttribute('src') || el.getAttribute('data-src') || el.currentSrc || ''"
            )
        except Exception:
            src = ""
        if str(src or "").startswith("data:image"):
            return str(src)

        try:
            style = await node.evaluate(
                "el => window.getComputedStyle(el).backgroundImage || el.getAttribute('style') || ''"
            )
        except Exception:
            style = ""
        matched = re.search(r"url\\([\"']?(data:image/[^\"')]+)[\"']?\\)", str(style or ""))
        if matched:
            return matched.group(1)

        likely_qr = False
        try:
            likely_qr = await node.evaluate(
                """
                (el) => {
                  const rect = el.getBoundingClientRect();
                  const text = (el.textContent || '').trim();
                  const hint = `${el.id || ''} ${el.className || ''} ${text}`.toLowerCase();
                  return (
                    /qr|code|scan/.test(hint) ||
                    (rect.width >= 120 && rect.height >= 120 && rect.width <= 420 && rect.height <= 420)
                  );
                }
                """
            )
        except Exception:
            likely_qr = False

        if likely_qr:
            try:
                screenshot = await node.screenshot(type="png")
            except Exception:
                screenshot = None
            if screenshot:
                encoded = base64.b64encode(screenshot).decode("utf-8")
                return f"data:image/png;base64,{encoded}"
        return ""

    async def _page_looks_authenticated(self, page: Any) -> bool:
        selectors = [
            "a[href*='/logout']",
            "a[href*='/people/']",
            ".nav-user-account",
            ".account-info",
        ]
        for selector in selectors:
            try:
                if await page.query_selector(selector) is not None:
                    return True
            except Exception:
                continue

        try:
            body_text = await page.text_content("body")
        except Exception:
            body_text = ""
        normalized = str(body_text or "").strip()
        if not normalized:
            return False
        positive_markers = ("我的豆瓣", "提醒", "豆邮", "退出登录", "个人主页")
        negative_markers = ("请先登录", "登录豆瓣", "扫码登录")
        return any(marker in normalized for marker in positive_markers) and not any(
            marker in normalized for marker in negative_markers
        )

    def _looks_like_authorized_cookie_set(self, cookies: list[dict[str, Any]]) -> bool:
        cookie_names = {str(item.get("name") or "") for item in cookies if isinstance(item, dict)}
        return bool({"dbcl2", "ck", "ap_v"}.intersection(cookie_names))

    async def _crawl_with_playwright_batch(
        self,
        page_requests: list[CommentPageRequest],
        concurrency: int,
        *,
        use_cookies: bool,
    ) -> list[CrawlPageOutcome]:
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
            if use_cookies:
                await self._load_cookies(context)
            semaphore = asyncio.Semaphore(max(1, concurrency))
            tasks = [
                asyncio.create_task(self._crawl_real_page(context, request, semaphore))
                for request in page_requests
            ]
            try:
                results = await asyncio.gather(*tasks)
            finally:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                try:
                    await context.close()
                except Exception:
                    pass
                try:
                    await browser.close()
                except Exception:
                    pass
        return sorted(results, key=lambda item: item.start_offset)

    async def _crawl_real_page(
        self,
        context: Any,
        request: CommentPageRequest,
        semaphore: asyncio.Semaphore,
    ) -> CrawlPageOutcome:
        async with semaphore:
            page = await context.new_page()
            try:
                response = await page.goto(request.page_url, wait_until="domcontentloaded", timeout=60000)
                status_code = response.status if response is not None else 200
                if status_code in {403, 429}:
                    return CrawlPageOutcome(
                        start_offset=request.start_offset,
                        rows=[],
                        error=f"评论页请求被拒绝: {status_code}",
                        blocked=True,
                    )

                await self._wait_for_page_barriers(page, request.page_url)
                await self._simulate_human_scroll(page)
                await self._simulate_human_wait()
                try:
                    await page.wait_for_selector("div.comment-item", timeout=15000)
                except Exception as exc:
                    block_reason = await self._extract_block_reason(page)
                    await self._log_page_debug(
                        "comment selector timeout",
                        page,
                        request.page_url,
                        block_reason=block_reason,
                    )
                    if block_reason:
                        raise CrawlerBlockedError(block_reason) from exc
                    raise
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
                      const usefulText =
                        node.querySelector(".comment-vote .votes")?.textContent?.trim() ||
                        node.querySelector(".comment-vote")?.textContent?.trim() ||
                        "";
                      return {
                        author,
                        content,
                        rating_class: ratingClass,
                        publish_time: publishTime,
                        useful_text: usefulText
                      };
                    })
                    """,
                )

                normalized = [self._normalize_review_row(row) for row in rows]
                return CrawlPageOutcome(
                    start_offset=request.start_offset,
                    rows=[row for row in normalized if row is not None],
                )
            except CrawlerBlockedError as exc:
                return CrawlPageOutcome(
                    start_offset=request.start_offset,
                    rows=[],
                    error=str(exc),
                    blocked=True,
                )
            except Exception as exc:
                await self._log_page_debug(
                    "comment crawl unexpected error",
                    page,
                    request.page_url,
                    block_reason=await self._extract_block_reason(page),
                )
                return CrawlPageOutcome(start_offset=request.start_offset, rows=[], error=str(exc))
            finally:
                try:
                    await page.close()
                except Exception:
                    pass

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
        matched = DATE_REGEX.search(value)
        if matched:
            return matched.group("date")
        return datetime.now(tz=SHANGHAI_TZ).date().isoformat()

    def _build_comment_page_requests(
        self,
        target_url: str,
        fetch_count: int,
        start_offset: int = 0,
    ) -> list[CommentPageRequest]:
        douban_id = parse_douban_id(target_url)
        if not douban_id:
            raise ValueError("无法从目标链接中识别豆瓣电影 ID")
        pages = max(1, math.ceil(fetch_count / self.config.page_size))
        requests: list[CommentPageRequest] = []
        for page_index in range(pages):
            page_start = start_offset + page_index * self.config.page_size
            page_url = (
                "https://movie.douban.com/subject/"
                f"{douban_id}/comments?start={page_start}&limit={self.config.page_size}"
                "&status=P&sort=new_score"
            )
            requests.append(CommentPageRequest(page_url=page_url, start_offset=page_start))
        return requests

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
        prepared_cookies = self._read_prepared_runtime_cookies()
        if prepared_cookies:
            await context.add_cookies(prepared_cookies)
            logger.info(
                "loaded %s crawler cookies into Playwright context: %s",
                len(prepared_cookies),
                [item.get("name") for item in prepared_cookies],
            )

    def _read_prepared_runtime_cookies(self) -> list[dict[str, Any]]:
        cookie_file = Path(os.getenv("CRAWLER_COOKIE_FILE", "/app/runtime/crawler_cookie.json"))
        if not cookie_file.exists():
            return []
        try:
            payload = json.loads(cookie_file.read_text(encoding="utf-8"))
        except Exception:
            return []
        cookies = payload.get("cookies") if isinstance(payload, dict) else None
        return self._prepare_cookies_for_context(cookies if isinstance(cookies, list) else [])

    def _prepare_cookies_for_context(self, cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
        prepared: list[dict[str, Any]] = []
        allowed_keys = {"name", "value", "url", "domain", "path", "expires", "httpOnly", "secure", "sameSite"}
        for item in cookies:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            value = str(item.get("value") or "")
            if not name:
                continue
            normalized = {key: item[key] for key in allowed_keys if key in item and item[key] is not None}
            normalized["name"] = name
            normalized["value"] = value

            url = str(normalized.get("url") or "").strip()
            domain = str(normalized.get("domain") or "").strip()
            path = str(normalized.get("path") or "").strip() or "/"

            if url:
                normalized["url"] = url
                normalized.pop("domain", None)
                normalized.pop("path", None)
            elif domain:
                normalized["domain"] = domain
                normalized["path"] = path
            else:
                continue

            prepared.append(normalized)
        return prepared

    async def _extract_text(self, page: Any, selector: str) -> str:
        node = await page.query_selector(selector)
        if node is None:
            return ""
        text = await node.text_content()
        return str(text or "").strip()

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

    async def _wait_for_page_barriers(
        self,
        page: Any,
        source_url: str,
        timeout_ms: int | None = None,
    ) -> None:
        current_timeout_ms = timeout_ms or int(os.getenv("CRAWLER_SECURITY_WAIT_TIMEOUT_MS", "20000"))
        deadline = asyncio.get_running_loop().time() + max(current_timeout_ms, 1000) / 1000

        while True:
            final_url = str(getattr(page, "url", "") or "")
            block_reason = await self._extract_block_reason(page)
            if block_reason and not self._looks_like_security_wait_url(final_url):
                await self._log_page_debug(
                    "page barrier blocked",
                    page,
                    source_url,
                    block_reason=block_reason,
                )
                raise CrawlerBlockedError(block_reason)
            if not self._looks_like_security_wait_url(final_url):
                return
            if asyncio.get_running_loop().time() >= deadline:
                await self._log_page_debug(
                    "security wait page timeout",
                    page,
                    source_url,
                    block_reason="豆瓣安全检查页未自动放行",
                )
                raise CrawlerBlockedError("豆瓣安全检查页未自动放行")
            await page.wait_for_timeout(1000)

    async def _extract_block_reason(self, page: Any) -> str | None:
        current_url = str(getattr(page, "url", "") or "")
        title = await self._read_page_title(page)
        normalized = await self._read_page_text(page)
        if self._looks_like_sorry_page(current_url, title):
            return "登录后访问评论页被豆瓣禁止访问"
        if not normalized:
            return "豆瓣页面为空或未完成加载" if self._looks_like_blocked_title(title) else None
        if self._is_blocked_page_text(normalized):
            matched = next(
                (
                    marker
                    for marker in (
                        "你的账号存在安全隐患",
                        "请在常用设备上使用",
                        "操作过于频繁",
                        "安全验证",
                        "异常请求",
                        "禁止访问",
                        "稍后再试",
                    )
                    if marker in normalized
                ),
                None,
            )
            if matched:
                return matched
            return "豆瓣页面返回风控或安全校验"
        if self._looks_like_blocked_title(title):
            return title
        return None

    def _is_blocked_page_text(self, normalized: str) -> bool:
        lowered = normalized.lower()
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
        return any(marker in normalized for marker in markers) or "request denied" in lowered

    def _looks_like_blocked_title(self, title: str) -> bool:
        normalized = str(title or "").strip()
        return normalized in {"禁止访问", "访问受限"} or "access denied" in normalized.lower()

    def _looks_like_sorry_page(self, page_url: str, title: str) -> bool:
        normalized_url = str(page_url or "").lower()
        return "www.douban.com/misc/sorry" in normalized_url or self._looks_like_blocked_title(title)

    def _looks_like_security_wait_url(self, page_url: str) -> bool:
        normalized_url = str(page_url or "").lower()
        return normalized_url.startswith("https://sec.douban.com/c")

    async def _log_page_debug(
        self,
        context: str,
        page: Any,
        source_url: str,
        *,
        block_reason: str | None,
    ) -> None:
        try:
            title = await self._read_page_title(page)
            body_preview = re.sub(r"\s+", " ", (await self._read_page_text(page))[:400]).strip()
            final_url = str(getattr(page, "url", "") or "")
        except Exception:
            title = ""
            body_preview = ""
            final_url = ""
        logger.warning(
            "%s: source_url=%s final_url=%s title=%s block_reason=%s body_preview=%s",
            context,
            source_url,
            final_url,
            title,
            block_reason,
            body_preview,
        )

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

    async def _crawl_with_simulated_batch(
        self,
        target_url: str,
        page_requests: list[CommentPageRequest],
        concurrency: int,
    ) -> list[CrawlPageOutcome]:
        semaphore = asyncio.Semaphore(max(1, concurrency))
        tasks = [
            asyncio.create_task(self._crawl_single_page(target_url, request.start_offset, semaphore))
            for request in page_requests
        ]
        pages = await asyncio.gather(*tasks)
        return sorted(pages, key=lambda item: item.start_offset)

    async def _crawl_single_page(
        self,
        target_url: str,
        start_offset: int,
        semaphore: asyncio.Semaphore,
    ) -> CrawlPageOutcome:
        async with semaphore:
            await self._simulate_human_wait()
            if random.random() < 0.03:
                return CrawlPageOutcome(
                    start_offset=start_offset,
                    rows=[],
                    error="HTTP 403 while crawling",
                    blocked=True,
                )

            douban_id = parse_douban_id(target_url) or "unknown"
            page_index = start_offset // self.config.page_size + 1
            base_day = date(2000, 1, 1) + timedelta(days=page_index)
            rows: list[dict[str, Any]] = []
            for idx in range(self.config.page_size):
                absolute_index = start_offset + idx
                rows.append(
                    {
                        "author": f"豆瓣用户{page_index:02d}-{idx:02d}",
                        "content": f"影片 {douban_id} 偏移{absolute_index} 模拟评论 {idx}",
                        "rating_stars": random.randint(3, 5),
                        "useful_count": 0,
                        "publish_time": base_day.isoformat(),
                        "publish_datetime": None,
                        "publish_time_raw": base_day.isoformat(),
                    }
                )
            return CrawlPageOutcome(start_offset=start_offset, rows=rows)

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
        frame = frame.copy()
        if "publish_datetime" not in frame.columns:
            frame.loc[:, "publish_datetime"] = None
        if "publish_time_raw" not in frame.columns:
            frame.loc[:, "publish_time_raw"] = frame["publish_time"]
        if "useful_count" not in frame.columns:
            frame.loc[:, "useful_count"] = 0
        frame.loc[:, "content"] = frame["content"].astype(str).str.strip()
        frame.loc[:, "publish_time_raw"] = (
            frame["publish_time_raw"].fillna(frame["publish_time"]).astype(str).str.strip()
        )
        frame = frame[frame["content"] != ""]
        frame = frame.copy()
        frame.loc[:, "publish_time"] = pd.to_datetime(frame["publish_time"], errors="coerce").dt.date
        frame.loc[:, "publish_datetime"] = pd.to_datetime(frame["publish_datetime"], errors="coerce")
        frame = frame.dropna(subset=["author", "content", "publish_time"])
        frame = frame.copy()
        dedupe_publish_key = frame["publish_datetime"].apply(
            lambda value: value.isoformat(timespec="seconds") if not pd.isna(value) else None
        )
        dedupe_publish_key = dedupe_publish_key.where(dedupe_publish_key.notna(), frame["publish_time"].astype(str))
        frame.loc[:, "_publish_key"] = dedupe_publish_key
        dedupe_columns = ["author", "content", "_publish_key", "rating_stars"]
        frame = frame.drop_duplicates(subset=dedupe_columns, keep="first")
        frame = frame.copy()
        frame.loc[:, "rating_stars"] = (
            frame["rating_stars"].fillna(3).clip(lower=1, upper=5).astype(int)
        )
        frame.loc[:, "useful_count"] = (
            pd.to_numeric(frame["useful_count"], errors="coerce").fillna(0).clip(lower=0).astype(int)
        )
        return [
            {
                "author": item["author"],
                "content": item["content"],
                "rating_stars": int(item["rating_stars"]),
                "useful_count": int(item["useful_count"]),
                "publish_time": item["publish_time"].isoformat(),
                "publish_datetime": (
                    item["publish_datetime"].isoformat(timespec="seconds")
                    if not pd.isna(item["publish_datetime"])
                    else None
                ),
                "publish_time_raw": item["publish_time_raw"] or item["publish_time"].isoformat(),
            }
            for item in frame.to_dict(orient="records")
        ]

    def _clean_reviews_without_pandas(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple[str, str, str, int | None]] = set()
        cleaned: list[dict[str, Any]] = []
        for row in rows:
            author = str(row.get("author", "")).strip()
            content = str(row.get("content", "")).strip()
            if not author or not content:
                continue
            publish_time = str(row.get("publish_time") or datetime.now(tz=UTC).date().isoformat())
            publish_datetime = str(row.get("publish_datetime") or "").strip() or None
            publish_time_raw = str(row.get("publish_time_raw") or publish_time).strip()
            rating_value = row.get("rating_stars", 3)
            rating = int(rating_value) if rating_value is not None else None
            if rating is not None:
                rating = max(1, min(5, rating))
            useful_count = max(0, int(row.get("useful_count") or 0))
            pair = (author, content, publish_datetime or publish_time, rating)
            if pair in seen:
                continue
            seen.add(pair)
            cleaned.append(
                {
                    "author": author,
                    "content": content,
                    "rating_stars": rating,
                    "useful_count": useful_count,
                    "publish_time": publish_time,
                    "publish_datetime": publish_datetime,
                    "publish_time_raw": publish_time_raw,
                }
            )
        return cleaned

    def _all_blocked(self, outcomes: list[CrawlPageOutcome]) -> bool:
        return bool(outcomes) and all(item.blocked for item in outcomes)

    def _build_batch_result(
        self,
        outcomes: list[CrawlPageOutcome],
        requested_count: int,
        start_offset: int,
    ) -> CrawlBatchResult:
        ordered = sorted(outcomes, key=lambda item: item.start_offset)
        contiguous_successes: list[CrawlPageOutcome] = []
        failed_pages = 0
        exhausted = False

        for outcome in ordered:
            if outcome.error:
                failed_pages += 1
                break
            contiguous_successes.append(outcome)
            if len(outcome.rows) < self.config.page_size:
                exhausted = True
                break

        for outcome in ordered[len(contiguous_successes) + failed_pages :]:
            if outcome.error:
                failed_pages += 1

        merged_rows: list[dict[str, Any]] = []
        for outcome in contiguous_successes:
            merged_rows.extend(outcome.rows)
        cleaned_rows = self._clean_reviews(merged_rows)[:requested_count]

        next_start_offset = start_offset
        if contiguous_successes:
            last_success = contiguous_successes[-1]
            if exhausted:
                next_start_offset = last_success.start_offset + len(last_success.rows)
            else:
                next_start_offset = start_offset + len(contiguous_successes) * self.config.page_size

        return CrawlBatchResult(
            rows=cleaned_rows,
            requested_count=requested_count,
            start_offset=start_offset,
            next_start_offset=next_start_offset,
            page_count=len(ordered),
            successful_pages=len(contiguous_successes),
            failed_pages=failed_pages,
            exhausted=exhausted,
        )
