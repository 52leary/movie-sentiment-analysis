from pathlib import Path

from app.workers.nlp import bootstrap_transformer


def test_bootstrap_uses_cached_model_before_download(monkeypatch, tmp_path):
    cache_dir = tmp_path / "hf-cache"
    cache_dir.mkdir()
    snapshot_calls: list[str] = []

    monkeypatch.setattr(
        bootstrap_transformer.settings,
        "nlp_transformer_model_name",
        "wen-666/bert-tiny-chinese-sentiment",
    )
    monkeypatch.setattr(
        bootstrap_transformer.settings,
        "nlp_transformer_local_files_only",
        True,
    )
    monkeypatch.setattr(
        bootstrap_transformer,
        "_ensure_cache_dir",
        lambda: cache_dir,
    )
    monkeypatch.setattr(
        bootstrap_transformer,
        "_validate_transformer_model",
        lambda model_ref, cache_dir=None: None,
    )

    def _unexpected_download(*args, **kwargs):
        snapshot_calls.append("called")
        raise AssertionError("snapshot_download should not be called when cache is valid")

    monkeypatch.setitem(__import__("sys").modules, "huggingface_hub", type("Hub", (), {"snapshot_download": _unexpected_download})())

    result = bootstrap_transformer.ensure_transformer_model()

    assert result == cache_dir
    assert snapshot_calls == []


def test_bootstrap_fails_fast_in_local_only_mode_when_cache_missing(monkeypatch, tmp_path):
    cache_dir = tmp_path / "hf-cache"
    cache_dir.mkdir()

    monkeypatch.setattr(
        bootstrap_transformer.settings,
        "nlp_transformer_model_name",
        "wen-666/bert-tiny-chinese-sentiment",
    )
    monkeypatch.setattr(
        bootstrap_transformer.settings,
        "nlp_transformer_local_files_only",
        True,
    )
    monkeypatch.setattr(
        bootstrap_transformer,
        "_ensure_cache_dir",
        lambda: cache_dir,
    )

    def _missing_cache(*args, **kwargs):
        raise OSError("cache missing")

    monkeypatch.setattr(
        bootstrap_transformer,
        "_validate_transformer_model",
        _missing_cache,
    )

    try:
        bootstrap_transformer.ensure_transformer_model()
    except RuntimeError as exc:
        assert "NLP_TRANSFORMER_LOCAL_FILES_ONLY=true" in str(exc)
    else:
        raise AssertionError("expected local-only bootstrap failure")


def test_bootstrap_downloads_when_cache_missing_and_remote_allowed(monkeypatch, tmp_path):
    cache_dir = tmp_path / "hf-cache"
    cache_dir.mkdir()
    snapshot_path = cache_dir / "models--wen-666--bert-tiny-chinese-sentiment" / "snapshots" / "abc123"
    validation_calls: list[str] = []

    monkeypatch.setattr(
        bootstrap_transformer.settings,
        "nlp_transformer_model_name",
        "wen-666/bert-tiny-chinese-sentiment",
    )
    monkeypatch.setattr(
        bootstrap_transformer.settings,
        "nlp_transformer_local_files_only",
        False,
    )
    monkeypatch.setattr(
        bootstrap_transformer,
        "_ensure_cache_dir",
        lambda: cache_dir,
    )

    def _validate(*args, **kwargs):
        validation_calls.append("validate")
        if len(validation_calls) == 1:
            raise OSError("cache missing")

    monkeypatch.setattr(
        bootstrap_transformer,
        "_validate_transformer_model",
        _validate,
    )

    def _download(*args, **kwargs):
        return str(snapshot_path)

    monkeypatch.setitem(__import__("sys").modules, "huggingface_hub", type("Hub", (), {"snapshot_download": _download})())

    result = bootstrap_transformer.ensure_transformer_model()

    assert result == snapshot_path
    assert validation_calls == ["validate", "validate"]
