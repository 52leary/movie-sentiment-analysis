from __future__ import annotations

from pathlib import Path

from app.core.config import settings
from app.workers.nlp.paths import resolve_runtime_path


def _looks_like_local_path(model_name: str) -> bool:
    normalized = model_name.strip()
    return normalized.startswith(("/", ".", "\\")) or ":" in normalized


def _ensure_cache_dir() -> Path:
    cache_dir = resolve_runtime_path(settings.nlp_transformer_cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _validate_transformer_model(model_ref: str, cache_dir: Path | None = None) -> None:
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    load_kwargs = {"local_files_only": True}
    if cache_dir is not None:
        load_kwargs["cache_dir"] = str(cache_dir)

    tokenizer = AutoTokenizer.from_pretrained(model_ref, **load_kwargs)
    model = AutoModelForSequenceClassification.from_pretrained(model_ref, **load_kwargs)
    print(
        "transformer model validation passed: "
        f"tokenizer={tokenizer.__class__.__name__} "
        f"model={model.__class__.__name__} "
        f"labels={getattr(model.config, 'id2label', {})}",
        flush=True,
    )


def _validate_cached_transformer_model(model_name: str, cache_dir: Path) -> bool:
    try:
        _validate_transformer_model(model_name, cache_dir=cache_dir)
    except (ImportError, ModuleNotFoundError):
        raise
    except Exception as exc:
        print(
            "transformer model cache validation failed; "
            f"will require download: {exc}",
            flush=True,
        )
        return False

    print("transformer model already available in local cache", flush=True)
    return True


def ensure_transformer_model() -> Path:
    model_name = settings.nlp_transformer_model_name.strip()
    if not model_name:
        raise RuntimeError("NLP_TRANSFORMER_MODEL_NAME is empty")

    if _looks_like_local_path(model_name):
        model_path = resolve_runtime_path(model_name)
        if not model_path.exists():
            raise FileNotFoundError(f"transformer model path not found: {model_path}")
        _validate_transformer_model(str(model_path))
        print(f"transformer model path ready: {model_path}", flush=True)
        return model_path

    cache_dir = _ensure_cache_dir()
    print(
        f"bootstrapping transformer model '{model_name}' into cache {cache_dir}",
        flush=True,
    )

    if _validate_cached_transformer_model(model_name, cache_dir):
        return cache_dir

    if settings.nlp_transformer_local_files_only:
        raise RuntimeError(
            "transformer model is not available in local cache while "
            "NLP_TRANSFORMER_LOCAL_FILES_ONLY=true; "
            "either prewarm the cache or disable local-only mode"
        )

    from huggingface_hub import snapshot_download

    snapshot_path = Path(
        snapshot_download(
            repo_id=model_name,
            cache_dir=str(cache_dir),
            local_files_only=False,
        )
    )
    _validate_transformer_model(model_name, cache_dir=cache_dir)
    print(f"transformer model cached at: {snapshot_path}", flush=True)
    return snapshot_path


def main() -> None:
    ensure_transformer_model()


if __name__ == "__main__":
    main()
