from pydantic import BaseModel, Field


class SpiderTaskRequest(BaseModel):
    target_url: str
    fetch_count: int = Field(ge=20, le=1000)


class SpiderAppendRequest(BaseModel):
    fetch_count: int = Field(ge=20, le=1000)


class GuestSpiderTaskRequest(BaseModel):
    target_url: str
