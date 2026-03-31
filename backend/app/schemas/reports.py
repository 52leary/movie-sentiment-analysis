from pydantic import BaseModel


class WordCloudItem(BaseModel):
    name: str
    value: int
