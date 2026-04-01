from importlib import import_module


def test_worker_engine_importable_from_app_package():
    module = import_module("app.workers.crawler.engine")
    assert hasattr(module, "DoubanCrawlerEngine")

