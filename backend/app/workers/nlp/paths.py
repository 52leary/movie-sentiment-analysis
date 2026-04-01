from pathlib import Path, PurePosixPath


def resolve_runtime_path(configured_path: str) -> Path:
    path = Path(configured_path)
    if path.exists():
        return path

    if configured_path.startswith("/app/"):
        backend_root = Path(__file__).resolve().parents[3]
        return backend_root / PurePosixPath(configured_path).relative_to("/app")

    return path
