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
    nlp_transformer_model_name: str = "uer/roberta-base-finetuned-jd-binary-chinese"
    nlp_transformer_batch_size: int = 16
    nlp_transformer_device: str = "cpu"
    nlp_low_confidence_threshold: float = 0.6
    nlp_model_path: str = "/app/runtime/nlp/snownlp/sentiment.marshal"
    nlp_keyword_top_n: int = 8
    nlp_default_batch_size: int = 100
    nlp_positive_threshold: float = 0.65
    nlp_neutral_threshold: float = 0.4


settings = Settings()
