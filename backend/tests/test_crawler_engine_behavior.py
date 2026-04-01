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

