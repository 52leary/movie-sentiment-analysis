from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="../.env.example",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "电影口碑分析系统 API"
    database_url: str = "mysql+aiomysql://root:root1234@mysql:3306/movie_review_demo"
    backend_cors_origins: list[str] = ["http://localhost:5173"]
    testing: bool = False
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"
    nlp_analyzer_backend: str = "transformer"
    nlp_transformer_model_name: str = "wen-666/bert-tiny-chinese-sentiment"
    nlp_transformer_model_type: str = "sequence_classification_2class"
    nlp_transformer_model_version: str = "transformer:v3-zh-binary-tiny"
    nlp_transformer_label_map: dict[str, str] = Field(
        default_factory=lambda: {
            "LABEL_0": "NEGATIVE",
            "LABEL_1": "POSITIVE",
            "0": "NEGATIVE",
            "1": "POSITIVE",
            "negative": "NEGATIVE",
            "positive": "POSITIVE",
            "NEGATIVE": "NEGATIVE",
            "POSITIVE": "POSITIVE",
            "neutral": "NEUTRAL",
            "NEUTRAL": "NEUTRAL",
        }
    )
    nlp_transformer_batch_size: int = 16
    nlp_transformer_device: str = "cpu"
    nlp_transformer_local_files_only: bool = True
    nlp_transformer_cache_dir: str = "/app/runtime/nlp/huggingface"
    nlp_transformer_init_timeout_seconds: float = 20.0
    nlp_transformer_inference_timeout_seconds: float = 8.0
    nlp_transformer_retry_cooldown_seconds: float = 30.0
    nlp_low_confidence_threshold: float = 0.6
    nlp_model_path: str = "/app/runtime/nlp/snownlp/sentiment.marshal"
    nlp_keyword_top_n: int = 8
    nlp_default_batch_size: int = 100
    nlp_task_stale_timeout_seconds: int = 600
    spider_task_stale_timeout_seconds: int = 600
    guest_spider_use_playwright: bool = True
    guest_spider_proxy_server: str = ""
    guest_spider_proxy_username: str = ""
    guest_spider_proxy_password: str = ""
    guest_spider_pages_per_bucket: int = 5
    guest_spider_page_size: int = 20
    nlp_positive_threshold: float = 0.65
    nlp_neutral_threshold: float = 0.4


settings = Settings()
