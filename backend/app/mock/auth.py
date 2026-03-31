def login_payload() -> dict:
    return {
        "token": "mock-jwt-token",
        "user": {
            "id": 1,
            "username": "admin",
            "role": "admin",
        },
    }
