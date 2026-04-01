from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    batch_size: int | None = None
    reprocess_failed: bool = False
