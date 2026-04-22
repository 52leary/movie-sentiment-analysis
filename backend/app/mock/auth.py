DEMO_ACCOUNTS = {
    "admin": {
        "id": 1,
        "username": "admin",
        "password": "password123",
        "display_name": "管理员",
    },
    "user": {
        "id": 2,
        "username": "user",
        "password": "password123",
        "display_name": "普通用户",
    },
}


def login_payload(username: str, password: str, role: str) -> dict:
    account = DEMO_ACCOUNTS.get(role)
    if account is None:
        raise ValueError("不支持的登录角色")
    if username != account["username"] or password != account["password"]:
        raise ValueError("账号或密码错误")

    return {
        "token": f"mock-{role}-jwt-token",
        "user": {
            "id": account["id"],
            "username": account["username"],
            "role": role,
            "display_name": account["display_name"],
        },
    }
