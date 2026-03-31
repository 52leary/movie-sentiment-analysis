from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    batch_size: int
