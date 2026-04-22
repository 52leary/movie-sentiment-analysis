import queue
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

from app.workers.nlp.analyzers.base import RawSentimentResult

POLARITY_LABELS: tuple[str, ...] = ("POSITIVE", "NEUTRAL", "NEGATIVE")


def _resolve_device_id(device: str) -> int:
    normalized = device.strip().lower()
    if normalized == "cpu":
        return -1
    if normalized.startswith("cuda:"):
        try:
            return int(normalized.split(":", 1)[1])
        except ValueError:
            return 0
    if normalized == "cuda":
        return 0
    return -1


def build_text_classification_pipeline(
    model_name: str,
    device: str,
    local_files_only: bool = True,
    cache_dir: str | None = None,
):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

    tokenizer = AutoTokenizer.from_pretrained(
        model_name,
        cache_dir=cache_dir,
        local_files_only=local_files_only,
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        cache_dir=cache_dir,
        local_files_only=local_files_only,
    )

    return pipeline(
        "text-classification",
        model=model,
        tokenizer=tokenizer,
        top_k=None,
        device=_resolve_device_id(device),
    )


class TransformerSentimentAnalyzer:
    def __init__(
        self,
        model_name: str,
        device: str = "cpu",
        batch_size: int = 16,
        label_map: dict[str, str] | None = None,
        local_files_only: bool = True,
        cache_dir: str | None = None,
        init_timeout_seconds: float = 20.0,
        inference_timeout_seconds: float = 8.0,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.local_files_only = local_files_only
        self.cache_dir = cache_dir
        self.init_timeout_seconds = max(0.01, float(init_timeout_seconds))
        self.inference_timeout_seconds = max(0.01, float(inference_timeout_seconds))
        self.label_map = self._build_label_map(label_map)
        self.pipeline = self._build_pipeline_with_timeout()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nlp-transformer")
        self._healthy = True

    def _run_pipeline(self, text: str):
        try:
            return self.pipeline([text], batch_size=self.batch_size, truncation=True)
        except TypeError:
            # Keep compatibility with lightweight test doubles that only accept
            # the historical positional batch_size argument.
            return self.pipeline([text], self.batch_size)

    def _build_pipeline_with_timeout(self):
        result_queue: queue.Queue[tuple[str, object]] = queue.Queue(maxsize=1)

        def _runner() -> None:
            try:
                pipeline = build_text_classification_pipeline(
                    self.model_name,
                    self.device,
                    self.local_files_only,
                    self.cache_dir,
                )
                result_queue.put(("ok", pipeline))
            except Exception as exc:  # pragma: no cover - exercised via caller behavior
                result_queue.put(("error", exc))

        thread = threading.Thread(
            target=_runner,
            name="nlp-transformer-init",
            daemon=True,
        )
        thread.start()

        try:
            status, payload = result_queue.get(timeout=self.init_timeout_seconds)
        except queue.Empty as exc:
            raise RuntimeError("transformer initialization timed out") from exc

        if status == "error":
            raise payload  # type: ignore[misc]
        return payload

    def _build_label_map(self, label_map: dict[str, str] | None) -> dict[str, str]:
        default_map = {
            "label_0": "NEGATIVE",
            "label_1": "NEUTRAL",
            "label_2": "POSITIVE",
            "0": "NEGATIVE",
            "1": "NEUTRAL",
            "2": "POSITIVE",
            "negative": "NEGATIVE",
            "neutral": "NEUTRAL",
            "positive": "POSITIVE",
            "neg": "NEGATIVE",
            "neu": "NEUTRAL",
            "pos": "POSITIVE",
        }
        for raw_label, mapped_label in (label_map or {}).items():
            normalized = str(mapped_label).upper()
            if normalized in POLARITY_LABELS:
                default_map[str(raw_label).strip().lower()] = normalized
        return default_map

    def _normalize_label(self, label: str) -> str | None:
        normalized = str(label).strip()
        if not normalized:
            return None

        direct_match = self.label_map.get(normalized.lower())
        if direct_match in POLARITY_LABELS:
            return direct_match

        upper_value = normalized.upper()
        if "POS" in upper_value:
            return "POSITIVE"
        if "NEU" in upper_value:
            return "NEUTRAL"
        if "NEG" in upper_value:
            return "NEGATIVE"
        return None

    def _defensive_probs(self) -> dict[str, float]:
        return {"POSITIVE": 0.0, "NEUTRAL": 1.0, "NEGATIVE": 0.0}

    def _normalize_candidates(self, candidates: list[dict]) -> dict[str, float]:
        mapped = {label: 0.0 for label in POLARITY_LABELS}
        for item in candidates:
            polarity = self._normalize_label(str(item.get("label", "")))
            if polarity is None:
                continue
            mapped[polarity] = max(mapped[polarity], float(item.get("score", 0.0)))

        total = sum(mapped.values())
        if total <= 0:
            return self._defensive_probs()

        return {
            label: round(max(0.0, score) / total, 4)
            for label, score in mapped.items()
        }

    def analyze(self, text: str) -> RawSentimentResult:
        if not self._healthy:
            raise RuntimeError("transformer analyzer unavailable")

        future = self._executor.submit(self._run_pipeline, text)
        try:
            outputs = future.result(timeout=self.inference_timeout_seconds)
        except FutureTimeoutError as exc:
            self._healthy = False
            future.cancel()
            raise RuntimeError("transformer inference timed out") from exc
        except Exception:
            self._healthy = False
            raise

        candidates = outputs[0] if outputs and isinstance(outputs[0], list) else outputs
        if isinstance(candidates, dict):
            normalized = self._normalize_candidates([candidates])
        elif isinstance(candidates, list):
            normalized = self._normalize_candidates(list(candidates))
        else:
            normalized = self._defensive_probs()

        raw_polarity = max(normalized.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(normalized[raw_polarity], 4),
            raw_probs={label: round(score, 4) for label, score in normalized.items()},
        )
