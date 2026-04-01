from pathlib import Path

from snownlp import sentiment

from app.core.config import settings
from app.workers.nlp.paths import resolve_runtime_path


def _read_lines(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"training data missing: {path}")

    lines = []
    seen: set[str] = set()
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line in seen:
            continue
        seen.add(line)
        lines.append(line)
    return lines


def train_sentiment_model(
    positive_path: Path | None = None,
    negative_path: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    base_dir = Path(__file__).resolve().parent
    positive_file = positive_path or base_dir / "training_data" / "positive.txt"
    negative_file = negative_path or base_dir / "training_data" / "negative.txt"
    model_file = output_path or resolve_runtime_path(settings.nlp_model_path)

    positive_samples = _read_lines(positive_file)
    negative_samples = _read_lines(negative_file)

    temp_dir = model_file.parent
    temp_dir.mkdir(parents=True, exist_ok=True)
    positive_clean = temp_dir / "positive.cleaned.txt"
    negative_clean = temp_dir / "negative.cleaned.txt"
    temp_model = temp_dir / f"{model_file.name}.tmp"

    positive_clean.write_text("\n".join(positive_samples) + "\n", encoding="utf-8")
    negative_clean.write_text("\n".join(negative_samples) + "\n", encoding="utf-8")

    sentiment.train(str(negative_clean), str(positive_clean))
    sentiment.save(str(temp_model))
    produced_model = next(
        (candidate for candidate in sorted(temp_dir.glob(f"{temp_model.name}*")) if candidate.is_file()),
        None,
    )
    if produced_model is None:
        raise FileNotFoundError(f"trained model file missing under {temp_dir}")

    final_model = model_file.with_name(f"{model_file.name}.3")
    produced_model.replace(final_model)
    return model_file


def main() -> None:
    model_path = train_sentiment_model()
    print(f"trained sentiment model -> {model_path}")


if __name__ == "__main__":
    main()
