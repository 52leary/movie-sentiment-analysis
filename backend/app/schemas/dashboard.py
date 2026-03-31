from pydantic import BaseModel


class TrendSeries(BaseModel):
    name: str
    data: list[int]
