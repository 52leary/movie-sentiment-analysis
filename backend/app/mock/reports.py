def sentiment_payload() -> dict:
    return {
        "positive": 80.5,
        "neutral": 15.0,
        "negative": 4.5,
    }


def wordcloud_payload() -> list[dict]:
    return [
        {"name": "震撼", "value": 2500},
        {"name": "自由", "value": 1800},
        {"name": "希望", "value": 1500},
        {"name": "救赎", "value": 1200},
    ]
