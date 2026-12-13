"""Small dependency-free smoke test for a running FinTrack stack."""
import json
import os
from urllib.request import Request, urlopen

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
WEB_URL = os.getenv("WEB_URL", "http://127.0.0.1:8080")
CHECK_WEB = os.getenv("CHECK_WEB", "0") == "1"
EMAIL = os.getenv("DEMO_EMAIL", "demo@fintrack.app")
PASSWORD = os.getenv("DEMO_PASSWORD", "Demo1234!")


def request(url: str, method: str = "GET", body: dict | None = None, token: str | None = None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(url, data=payload, headers=headers, method=method), timeout=10) as response:
        return response.status, json.loads(response.read()) if response.headers.get_content_type() == "application/json" else response.read().decode()


status, health = request(f"{API_URL}/health")
assert status == 200 and health["status"] == "ok"
if CHECK_WEB:
    status, html = request(WEB_URL)
    assert status == 200 and "flutter" in html
status, login = request(f"{API_URL}/api/v1/auth/login", "POST", {"email": EMAIL, "password": PASSWORD})
assert status == 200 and login.get("access_token")
status, summary = request(f"{API_URL}/api/v1/dashboard/summary", token=login["access_token"])
assert status == 200 and "available_balance" in summary
print("E2E smoke passed: frontend + health + login + dashboard")
