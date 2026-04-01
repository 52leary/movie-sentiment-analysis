import asyncio

import pytest

import app.workers.crawler.engine as crawler_engine
from app.workers.crawler.engine import DoubanCrawlerEngine


def test_crawler_requires_real_path_by_default(monkeypatch):
    monkeypatch.setenv("CRAWLER_USE_PLAYWRIGHT", "true")
    monkeypatch.delenv("CRAWLER_ALLOW_SIMULATED", raising=False)
    monkeypatch.setattr(crawler_engine, "async_playwright", None)

    engine = DoubanCrawlerEngine()
    with pytest.raises(RuntimeError):
        asyncio.run(engine.crawl_reviews("https://movie.douban.com/subject/1292052/", 20))


def test_crawler_allows_simulated_mode_when_enabled(monkeypatch):
    monkeypatch.setenv("CRAWLER_USE_PLAYWRIGHT", "false")
    monkeypatch.setenv("CRAWLER_ALLOW_SIMULATED", "true")

    engine = DoubanCrawlerEngine()
    rows = asyncio.run(engine.crawl_reviews("https://movie.douban.com/subject/1292052/", 20))
    assert rows
    assert "模拟评论" in rows[0]["content"]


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
