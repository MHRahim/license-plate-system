import httpx
from typing import Optional

class APIClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8000"):
        self.base_url = base_url.rstrip("/")
        self.token: Optional[str] = None
        self.user_info: dict = {}

    @property
    def headers(self) -> dict:
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        return {}

    def login(self, username: str, password: str) -> dict:
        resp = httpx.post(
            f"{self.base_url}/api/auth/login",
            json={"username": username, "password": password},
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
        self.token = data["access_token"]
        self.user_info = data
        return data

    def logout(self):
        if self.token:
            try:
                httpx.post(f"{self.base_url}/api/auth/logout", headers=self.headers, timeout=5.0)
            except Exception:
                pass
        self.token = None
        self.user_info = {}

    def get(self, path: str, params: Optional[dict] = None):
        resp = httpx.get(f"{self.base_url}{path}", headers=self.headers, params=params, timeout=10.0)
        resp.raise_for_status()
        return resp.json()

    def post(self, path: str, json_data: Optional[dict] = None):
        resp = httpx.post(f"{self.base_url}{path}", headers=self.headers, json=json_data, timeout=15.0)
        resp.raise_for_status()
        return resp.json()

    def put(self, path: str, json_data: dict):
        resp = httpx.put(f"{self.base_url}{path}", headers=self.headers, json=json_data, timeout=10.0)
        resp.raise_for_status()
        return resp.json()

    def patch(self, path: str, json_data: dict):
        resp = httpx.patch(f"{self.base_url}{path}", headers=self.headers, json=json_data, timeout=10.0)
        resp.raise_for_status()
        return resp.json()

    def delete(self, path: str):
        resp = httpx.delete(f"{self.base_url}{path}", headers=self.headers, timeout=10.0)
        resp.raise_for_status()
        return resp.json()
