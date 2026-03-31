from datetime import datetime


def movies_payload(page: int, size: int) -> dict:
    return {
        "total": 1,
        "page": page,
        "size": size,
        "items": [
            {
                "id": 1001,
                "douban_id": "1292052",
                "title": "肖申克的救赎",
                "poster_url": "https://img3.doubanio.com/view/photo/s_ratio_poster/public/p480747492.jpg",
                "rating": 9.7,
                "review_count": 8500,
                "spider_status": "idle",
                "last_crawled_at": "2026-03-31T10:00:00Z",
            }
        ],
    }


def reviews_payload(movie_id: int, page: int, size: int) -> dict:
    _ = movie_id
    return {
        "total": 8500,
        "page": page,
        "size": size,
        "items": [
            {
                "id": 50012,
                "author": "用户A",
                "content": "自由的具象化，伟大的电影！",
                "rating_stars": 5,
                "publish_time": "2008-01-01",
                "nlp_polarity": "positive",
                "nlp_score": 0.98,
            }
        ],
    }


def spider_task_payload() -> dict:
    timestamp = int(datetime.utcnow().timestamp())
    return {
        "task_id": f"mock-task-{timestamp}",
        "status": "pending",
        "movie_id": 1001,
    }
