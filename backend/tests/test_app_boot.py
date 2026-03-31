from importlib import import_module


def test_fastapi_app_can_be_imported():
    module = import_module("app.main")
    assert module.app.title == "电影口碑分析系统 API"
