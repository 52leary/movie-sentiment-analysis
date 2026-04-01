from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    batch_size: int | None = None
    reprocess_failed: bool = False


class NlpResultsQuery(BaseModel):
    polarity: str | None = None
    status: str | None = None
    limit: int = 50
