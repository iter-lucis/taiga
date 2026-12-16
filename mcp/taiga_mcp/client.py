"""Тонкий клиент REST API Taiga: вход по логину/паролю, повторный вход при 401."""

import os
from pathlib import Path

import httpx

CREDENTIALS_FILE = Path.home() / ".config" / "taiga-mcp" / "credentials.env"


def _load_settings() -> dict[str, str]:
    """Настройки из env, недостающие — из ~/.config/taiga-mcp/credentials.env (секрет не в конфиге MCP)."""
    settings = {}
    if CREDENTIALS_FILE.exists():
        for line in CREDENTIALS_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                settings[key.strip()] = value.strip()
    for key in ("TAIGA_URL", "TAIGA_TOKEN", "TAIGA_USERNAME", "TAIGA_PASSWORD"):
        if os.environ.get(key):
            settings[key] = os.environ[key]
    # Ключ приложения не зависит от пароля; логин/пароль — запасной способ входа.
    needed = ("TAIGA_URL", "TAIGA_TOKEN") if settings.get("TAIGA_TOKEN") else ("TAIGA_URL", "TAIGA_USERNAME", "TAIGA_PASSWORD")
    missing = [k for k in needed if not settings.get(k)]
    if missing:
        raise RuntimeError(f"Не заданы {', '.join(missing)} (или TAIGA_TOKEN): env или {CREDENTIALS_FILE}")
    return settings


class TaigaError(Exception):
    pass


class TaigaClient:
    def __init__(self) -> None:
        s = _load_settings()
        self._app_token = s.get("TAIGA_TOKEN")
        self._username = s.get("TAIGA_USERNAME")
        self._password = s.get("TAIGA_PASSWORD")
        self.base_url = s["TAIGA_URL"].rstrip("/")
        self._http = httpx.Client(
            base_url=f"{self.base_url}/api/v1",
            # Без пагинации Taiga отдаёт список целиком — для трекера одной компании это нормально.
            headers={"x-disable-pagination": "True", "Accept-Language": "ru"},
            # Сеть до сервера местами теряет SYN: соединение повторяем — запрос при этом ещё не ушёл, дубля не будет.
            transport=httpx.HTTPTransport(retries=15),
            timeout=httpx.Timeout(30, connect=5),
        )
        self._token: str | None = None

    def _login(self) -> None:
        r = self._http.post("/auth", json={"type": "normal", "username": self._username, "password": self._password})
        if r.status_code != 200:
            raise TaigaError(f"Вход в Taiga не удался ({r.status_code}): {r.text[:300]}")
        self._token = r.json()["auth_token"]

    def request(self, method: str, path: str, **kwargs):
        if self._app_token:
            r = self._http.request(method, path, headers={"Authorization": f"Application {self._app_token}"}, **kwargs)
            if r.status_code == 401:
                raise TaigaError("Ключ приложения Taiga не принят: отозван? Выпустите новый (README)")
            if r.status_code >= 400:
                raise TaigaError(f"{method} {path} → {r.status_code}: {r.text[:500]}")
            return r.json() if r.content else None
        for attempt in range(2):
            if self._token is None:
                self._login()
            r = self._http.request(method, path, headers={"Authorization": f"Bearer {self._token}"}, **kwargs)
            if r.status_code == 401 and attempt == 0:
                self._token = None  # токен протух — входим заново
                continue
            if r.status_code >= 400:
                raise TaigaError(f"{method} {path} → {r.status_code}: {r.text[:500]}")
            return r.json() if r.content else None
        raise TaigaError("Не удалось авторизоваться в Taiga")

    def get(self, path: str, **params):
        return self.request("GET", path, params={k: v for k, v in params.items() if v is not None})

    def post(self, path: str, body: dict):
        return self.request("POST", path, json=body)

    def patch(self, path: str, body: dict):
        return self.request("PATCH", path, json=body)
