import asyncio

import pytest

from app.core.config import settings
import app.workers.crawler.engine as crawler_engine
import app.workers.crawler.guest_engine as guest_engine_module
from app.workers.crawler.engine import (
    CommentPageRequest,
    CrawlPageOutcome,
    CrawlerBlockedError,
    DoubanCrawlerEngine,
)
from app.workers.crawler.guest_engine import GuestSpiderConfigError, GuestTunnelCrawlerEngine


def test_crawler_requires_real_path_by_default(monkeypatch):
    monkeypatch.setenv("CRAWLER_USE_PLAYWRIGHT", "true")
    monkeypatch.delenv("CRAWLER_ALLOW_SIMULATED", raising=False)
    monkeypatch.setattr(crawler_engine, "async_playwright", None)

    engine = DoubanCrawlerEngine()
    with pytest.raises(RuntimeError):
        asyncio.run(engine.crawl_review_batch("https://movie.douban.com/subject/1292052/", 20))


def test_crawler_allows_simulated_mode_when_enabled(monkeypatch):
    monkeypatch.setenv("CRAWLER_USE_PLAYWRIGHT", "false")
    monkeypatch.setenv("CRAWLER_ALLOW_SIMULATED", "true")

    engine = DoubanCrawlerEngine()
    result = asyncio.run(engine.crawl_review_batch("https://movie.douban.com/subject/1292052/", 20, start_offset=40))
    assert result.rows
    assert result.start_offset == 40
    assert result.next_start_offset == 60
    assert "偏移40" in result.rows[0]["content"]


def test_fetch_movie_profile_uses_subject_homepage_and_extracts_metadata(monkeypatch):
    class _FakeResponse:
        status = 200

    class _FakeNode:
        def __init__(self, text: str = "") -> None:
            self._text = text

        async def text_content(self):
            return self._text

    class _FakePage:
        def __init__(self) -> None:
            self.visited_url = ""
            self._text_by_selector = {
                "span[property='v:itemreviewed']": "霸王别姬",
                "strong[property='v:average']": "9.6",
            }
            self._poster_by_selector = {
                "#mainpic img": "https://img3.doubanio.com/view/photo/s_ratio_poster/public/p1910813120.jpg"
            }

        async def goto(self, url: str, **kwargs):
            self.visited_url = url
            return _FakeResponse()

        async def title(self):
            return "霸王别姬 (豆瓣)"

        async def query_selector(self, selector: str):
            if selector in self._text_by_selector:
                return _FakeNode(self._text_by_selector[selector])
            if selector in self._poster_by_selector:
                return _FakeNode()
            return None

        async def eval_on_selector(self, selector: str, _expression: str):
            return self._poster_by_selector.get(selector, "")

        async def close(self):
            return None

    class _FakeContext:
        def __init__(self, page: _FakePage) -> None:
            self._page = page

        async def new_page(self):
            return self._page

        async def close(self):
            return None

    class _FakeBrowser:
        def __init__(self, page: _FakePage) -> None:
            self._page = page

        async def new_context(self, **kwargs):
            return _FakeContext(self._page)

        async def close(self):
            return None

    class _FakeChromium:
        def __init__(self, page: _FakePage) -> None:
            self._page = page

        async def launch(self, **kwargs):
            return _FakeBrowser(self._page)

    class _FakePlaywright:
        def __init__(self, page: _FakePage) -> None:
            self.chromium = _FakeChromium(page)

    class _FakePlaywrightManager:
        def __init__(self, page: _FakePage) -> None:
            self._page = page

        async def __aenter__(self):
            return _FakePlaywright(self._page)

        async def __aexit__(self, exc_type, exc, tb):
            return False

    page = _FakePage()
    monkeypatch.setattr(crawler_engine, "async_playwright", lambda: _FakePlaywrightManager(page))

    engine = DoubanCrawlerEngine()
    monkeypatch.setattr(engine, "_simulate_human_wait", lambda: asyncio.sleep(0))
    monkeypatch.setattr(engine, "_load_cookies", lambda *_args, **_kwargs: asyncio.sleep(0))

    result = asyncio.run(engine.fetch_movie_profile("https://movie.douban.com/subject/1292052/"))

    assert page.visited_url == "https://movie.douban.com/subject/1292052/"
    assert result["title"] == "霸王别姬"
    assert result["poster_url"] == "https://img3.doubanio.com/view/photo/s_ratio_poster/public/p1910813120.jpg"
    assert result["rating"] == 9.6


def test_start_auth_session_reports_anti_bot_status(monkeypatch):
    class _FakeResponse:
        status = 418

    class _FakePage:
        async def goto(self, url: str, **kwargs):
            return _FakeResponse()

    class _FakeContext:
        async def new_page(self):
            return _FakePage()

    class _FakeBrowser:
        async def new_context(self, **kwargs):
            return _FakeContext()

    class _FakeChromium:
        async def launch(self, **kwargs):
            return _FakeBrowser()

    class _FakePlaywright:
        chromium = _FakeChromium()

    class _FakeManager:
        async def __aenter__(self):
            return _FakePlaywright()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(crawler_engine, "async_playwright", lambda: _FakeManager())

    engine = DoubanCrawlerEngine()

    with pytest.raises(CrawlerBlockedError):
        asyncio.run(engine.start_auth_session())


def test_start_auth_session_reports_missing_browser_binary(monkeypatch):
    class _FakeChromium:
        async def launch(self, **kwargs):
            raise RuntimeError("Executable doesn't exist at /missing/chromium")

    class _FakePlaywright:
        chromium = _FakeChromium()

    class _FakeManager:
        async def __aenter__(self):
            return _FakePlaywright()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(crawler_engine, "async_playwright", lambda: _FakeManager())

    engine = DoubanCrawlerEngine()

    with pytest.raises(RuntimeError, match="playwright install chromium"):
        asyncio.run(engine.start_auth_session())


def test_build_batch_result_stops_at_first_failed_gap():
    engine = DoubanCrawlerEngine()

    result = engine._build_batch_result(
        [
            CrawlPageOutcome(
                start_offset=0,
                rows=[
                    {
                        "author": f"A-{index}",
                        "content": f"第一页-{index}",
                        "rating_stars": 5,
                        "publish_time": "2024-01-01",
                    }
                    for index in range(20)
                ],
            ),
            CrawlPageOutcome(start_offset=20, rows=[], error="blocked"),
            CrawlPageOutcome(
                start_offset=40,
                rows=[{"author": "C", "content": "第三页", "rating_stars": 5, "publish_time": "2024-01-03"}],
            ),
        ],
        requested_count=60,
        start_offset=0,
    )

    assert len(result.rows) == 20
    assert result.next_start_offset == 20
    assert result.failed_pages == 1


def test_comment_page_requests_support_custom_start_offset():
    engine = DoubanCrawlerEngine()

    requests = engine._build_comment_page_requests(
        "https://movie.douban.com/subject/1292052/",
        fetch_count=40,
        start_offset=60,
    )

    assert [item.start_offset for item in requests] == [60, 80]
    assert "start=60" in requests[0].page_url
    assert "start=80" in requests[1].page_url


def test_normalize_review_row_extracts_useful_count_and_full_publish_datetime():
    engine = DoubanCrawlerEngine()

    row = engine._normalize_review_row(
        {
            "author": "用户A",
            "content": "评论内容",
            "rating_class": "allstar40 rating",
            "publish_time": "2024-01-02 03:04:05",
            "useful_text": "18 有用",
        }
    )

    assert row == {
        "author": "用户A",
        "content": "评论内容",
        "rating_stars": 4,
        "useful_count": 18,
        "publish_time": "2024-01-02",
        "publish_datetime": "2024-01-02T03:04:05",
        "publish_time_raw": "2024-01-02 03:04:05",
    }


def test_clean_reviews_keeps_date_only_rows_compatible():
    engine = DoubanCrawlerEngine()

    cleaned = engine._clean_reviews(
        [
            {
                "author": "仅日期用户",
                "content": "只有日期",
                "rating_stars": 5,
                "useful_count": 0,
                "publish_time": "2024-01-02",
                "publish_datetime": None,
                "publish_time_raw": "2024-01-02",
            }
        ]
    )

    assert cleaned == [
        {
            "author": "仅日期用户",
            "content": "只有日期",
            "rating_stars": 5,
            "useful_count": 0,
            "publish_time": "2024-01-02",
            "publish_datetime": None,
            "publish_time_raw": "2024-01-02",
        }
    ]


def test_prepare_cookies_for_context_skips_incomplete_entries():
    engine = DoubanCrawlerEngine()

    prepared = engine._prepare_cookies_for_context(
        [
            {"name": "dbcl2", "value": "bad-without-scope"},
            {"name": "ck", "value": "ok-domain", "domain": ".douban.com"},
            {"name": "ap_v", "value": "ok-url", "url": "https://www.douban.com/"},
        ]
    )

    assert prepared == [
        {"name": "ck", "value": "ok-domain", "domain": ".douban.com", "path": "/"},
        {"name": "ap_v", "value": "ok-url", "url": "https://www.douban.com/"},
    ]


def test_validate_cookies_returns_invalid_when_cookie_shape_incomplete(monkeypatch):
    engine = DoubanCrawlerEngine()
    monkeypatch.setattr(crawler_engine, "async_playwright", None)

    result = asyncio.run(engine.validate_cookies([{"name": "dbcl2", "value": "bad-without-scope"}]))

    assert result["status"] == "INVALID"
    assert "格式不完整" in result["message"]


def test_crawl_real_page_marks_security_prompt_as_blocked(monkeypatch):
    class _FakeResponse:
        status = 200

    class _FakePage:
        async def goto(self, url: str, **kwargs):
            return _FakeResponse()

        async def wait_for_selector(self, selector: str, **kwargs):
            raise TimeoutError("selector timeout")

        async def text_content(self, selector: str):
            if selector == "body":
                return "你的账号存在安全隐患，请在常用设备上使用 豆瓣 App App 扫码登录"
            return ""

        async def close(self):
            return None

    class _FakeContext:
        async def new_page(self):
            return _FakePage()

    engine = DoubanCrawlerEngine()
    monkeypatch.setattr(engine, "_simulate_human_scroll", lambda *_args, **_kwargs: asyncio.sleep(0))
    monkeypatch.setattr(engine, "_simulate_human_wait", lambda: asyncio.sleep(0))

    result = asyncio.run(
        engine._crawl_real_page(
            _FakeContext(),
            CommentPageRequest(
                page_url="https://movie.douban.com/subject/1292052/comments?start=0&limit=20",
                start_offset=0,
            ),
            asyncio.Semaphore(1),
        )
    )

    assert result.blocked is True
    assert "安全隐患" in str(result.error)


def test_extract_block_reason_detects_authenticated_sorry_redirect():
    class _FakePage:
        url = (
            "https://www.douban.com/misc/sorry?original-url="
            "https%3A%2F%2Fmovie.douban.com%2Fsubject%2F1889243%2Fcomments"
        )

        async def title(self):
            return "禁止访问"

        async def text_content(self, selector: str):
            if selector == "body":
                return "豆友示例账号 个人主页 我的订单"
            return ""

    engine = DoubanCrawlerEngine()

    reason = asyncio.run(engine._extract_block_reason(_FakePage()))

    assert reason == "登录后访问评论页被豆瓣禁止访问"


def test_wait_for_page_barriers_allows_security_wait_redirect(monkeypatch):
    class _FakePage:
        def __init__(self) -> None:
            self.url = "https://sec.douban.com/c?r=https%3A%2F%2Fmovie.douban.com%2Fsubject%2F1889243%2Fcomments"
            self._wait_calls = 0

        async def title(self):
            return "豆瓣" if "sec.douban.com" in self.url else "星际穿越 短评"

        async def text_content(self, selector: str):
            if selector != "body":
                return ""
            return "载入中 ..." if "sec.douban.com" in self.url else "评论内容"

        async def wait_for_timeout(self, _timeout_ms: int):
            self._wait_calls += 1
            if self._wait_calls >= 2:
                self.url = "https://movie.douban.com/subject/1889243/comments?start=0&limit=20"

    engine = DoubanCrawlerEngine()

    asyncio.run(
        engine._wait_for_page_barriers(
            _FakePage(),
            "https://movie.douban.com/subject/1889243/comments?start=0&limit=20",
            timeout_ms=5000,
        )
    )


def test_crawl_review_batch_keeps_authenticated_boundary_when_blocked(monkeypatch):
    monkeypatch.setenv("CRAWLER_USE_PLAYWRIGHT", "true")
    monkeypatch.delenv("CRAWLER_ALLOW_SIMULATED", raising=False)
    monkeypatch.setattr(crawler_engine, "async_playwright", object())

    engine = DoubanCrawlerEngine()
    calls: list[tuple[int, bool]] = []

    async def fake_batch(page_requests, concurrency, *, use_cookies):
        calls.append((concurrency, use_cookies))
        return [
            CrawlPageOutcome(
                start_offset=page_requests[0].start_offset,
                rows=[],
                error="登录后访问评论页被豆瓣禁止访问",
                blocked=True,
            )
        ]

    monkeypatch.setattr(engine, "_crawl_with_playwright_batch", fake_batch)

    with pytest.raises(RuntimeError, match="真实抓取失败"):
        asyncio.run(engine.crawl_review_batch("https://movie.douban.com/subject/1292052/", 20))

    assert calls == [(engine.config.max_concurrency, True)]


def test_guest_engine_builds_fixed_15_page_requests(monkeypatch):
    monkeypatch.setattr(settings, "guest_spider_pages_per_bucket", 5)
    monkeypatch.setattr(settings, "guest_spider_page_size", 20)

    engine = GuestTunnelCrawlerEngine()
    requests = engine.build_fixed_page_requests("https://movie.douban.com/subject/1292052/")

    assert len(requests) == 15
    assert requests[0].bucket_code == "h"
    assert requests[0].start_offset == 0
    assert "percent_type=h" in requests[0].page_url
    assert requests[4].start_offset == 80
    assert requests[5].bucket_code == "m"
    assert "percent_type=m" in requests[5].page_url
    assert requests[-1].bucket_code == "l"
    assert requests[-1].start_offset == 80


def test_guest_engine_requires_proxy_config(monkeypatch):
    monkeypatch.setattr(guest_engine_module, "async_playwright", object())
    monkeypatch.setattr(settings, "guest_spider_use_playwright", True)
    monkeypatch.setattr(settings, "guest_spider_proxy_server", "")
    monkeypatch.setattr(settings, "guest_spider_proxy_username", "")
    monkeypatch.setattr(settings, "guest_spider_proxy_password", "")

    engine = GuestTunnelCrawlerEngine()

    with pytest.raises(GuestSpiderConfigError, match="GUEST_SPIDER_PROXY"):
        asyncio.run(engine.crawl_fixed_guest_batch("https://movie.douban.com/subject/1292052/"))


def test_guest_engine_returns_bucket_progress(monkeypatch):
    class _FakeResponse:
        status = 200

    class _FakePage:
        def __init__(self) -> None:
            self.url = ""

        async def goto(self, url: str, **kwargs):
            self.url = url
            return _FakeResponse()

        async def wait_for_selector(self, selector: str, **kwargs):
            assert selector == "div.comment-item"
            return None

        async def eval_on_selector_all(self, selector: str, _expression: str, bucket_code: str):
            assert selector == "div.comment-item"
            return [
                {
                    "author": f"{bucket_code}-user",
                    "content": f"{bucket_code}-content",
                    "rating_class": "allstar40 rating",
                    "publish_time": "2024-01-01 08:00:00",
                    "useful_text": "12 有用",
                    "comment_bucket": bucket_code,
                }
            ]

        async def query_selector(self, selector: str):
            if selector in {"#content h1", "strong[property='v:average']"}:
                return object()
            return None

        async def eval_on_selector(self, selector: str, _expression: str):
            return ""

        async def text_content(self, selector: str):
            if selector == "body":
                return "正常页面"
            return ""

        async def title(self):
            return "测试电影 的短评"

        async def evaluate(self, _script: str):
            return None

        async def wait_for_timeout(self, _ms: int):
            return None

        async def close(self):
            return None

    class _FakeContext:
        async def new_page(self):
            return _FakePage()

        async def close(self):
            return None

    class _FakeBrowser:
        async def new_context(self, **kwargs):
            return _FakeContext()

        async def close(self):
            return None

    class _FakeChromium:
        async def launch(self, **kwargs):
            return _FakeBrowser()

    class _FakePlaywright:
        chromium = _FakeChromium()

    class _FakePlaywrightManager:
        async def __aenter__(self):
            return _FakePlaywright()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(guest_engine_module, "async_playwright", lambda: _FakePlaywrightManager())
    monkeypatch.setattr(settings, "guest_spider_use_playwright", True)
    monkeypatch.setattr(settings, "guest_spider_proxy_server", "http://proxy.example:8080")
    monkeypatch.setattr(settings, "guest_spider_proxy_username", "demo")
    monkeypatch.setattr(settings, "guest_spider_proxy_password", "secret")

    engine = GuestTunnelCrawlerEngine()
    monkeypatch.setattr(engine, "_simulate_human_scroll", lambda *_args, **_kwargs: asyncio.sleep(0))
    monkeypatch.setattr(engine, "_simulate_human_wait", lambda: asyncio.sleep(0))
    async def fake_extract_profile(*_args, **_kwargs):
        return {
            "title": "测试电影",
            "poster_url": "https://img.example.com/poster.jpg",
            "rating": 8.8,
        }

    monkeypatch.setattr(engine, "_extract_profile_from_page", fake_extract_profile)

    result = asyncio.run(engine.crawl_fixed_guest_batch("https://movie.douban.com/subject/1292052/"))

    assert result.target_count == 300
    assert result.failed_pages == 0
    assert result.processed_reviews == 3
    assert [item["finished_pages"] for item in result.bucket_progress] == [5, 5, 5]
    assert result.rows[0]["crawler_source"] == "guest_tunnel"
    assert result.rows[0]["comment_bucket"] == "h"
