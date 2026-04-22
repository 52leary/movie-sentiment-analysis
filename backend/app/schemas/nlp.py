from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    batch_size: int | None = None
    reprocess_failed: bool = False


class NlpResultsQuery(BaseModel):
    polarity: str | None = None
    status: str | None = None
    page: int = 1
    page_size: int = 10
    sort_by: str = "nlp_score"
    sort_order: str = "desc"
    score_min: float | None = None
    score_max: float | None = None
