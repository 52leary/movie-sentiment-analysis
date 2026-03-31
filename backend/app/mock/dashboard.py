def stats_payload() -> dict:
    return {
        "total_movies": 128,
        "total_reviews": 45210,
        "analyzed_reviews": 38000,
        "pending_tasks": 3,
    }


def trend_payload() -> dict:
    return {
        "dates": ["2026-03-25", "2026-03-26", "2026-03-27"],
        "series": [
            {"name": "新增评价数", "data": [120, 350, 890]},
            {"name": "新分析数", "data": [100, 300, 800]},
        ],
    }
