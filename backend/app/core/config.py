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


settings = Settings()
