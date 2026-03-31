from pydantic import BaseModel


class SpiderTaskRequest(BaseModel):
    target_url: str
    fetch_count: int
