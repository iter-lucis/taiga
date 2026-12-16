"""Выпускает ключ приложения Taiga для MCP и кладёт его в ~/.config/taiga-mcp/credentials.env вместо пароля.

Запуск: TAIGA_USERNAME=tea TAIGA_PASSWORD=... uv run python issue_token.py [id приложения]
Ключ живёт, пока его не отзовут (Django admin → Application tokens), и не зависит от смены пароля.
"""

import sys

from taiga_mcp.client import CREDENTIALS_FILE, TaigaClient

# Приложение «Claude Code MCP» на taiga.netsurfers.ru (создано в Django admin → Applications).
APP_ID = sys.argv[1] if len(sys.argv) > 1 else "56c185da-4b1b-42dc-805d-6731423be4f3"

client = TaigaClient()
if not (client._username and client._password):
    sys.exit("Задайте TAIGA_USERNAME и TAIGA_PASSWORD")
client._app_token = None  # входим паролем, даже если в файле уже лежит старый ключ
code = client.post("/application-tokens/authorize", {"application": APP_ID, "state": "mcp"})["auth_code"]
token = client.post("/application-tokens/validate", {"application": APP_ID, "auth_code": code, "state": "mcp"})["token"]
lines = CREDENTIALS_FILE.read_text(encoding="utf-8").splitlines() if CREDENTIALS_FILE.exists() else []
lines = [l for l in lines if not l.startswith(("TAIGA_TOKEN=", "TAIGA_USERNAME=", "TAIGA_PASSWORD="))]
CREDENTIALS_FILE.parent.mkdir(parents=True, exist_ok=True)
if not any(l.startswith("TAIGA_URL=") for l in lines):
    lines.insert(0, f"TAIGA_URL={client.base_url}")
CREDENTIALS_FILE.write_text("\n".join(lines + [f"TAIGA_TOKEN={token}"]) + "\n", encoding="utf-8")
print(f"Ключ сохранён в {CREDENTIALS_FILE}; перезапустите MCP (/mcp, taiga, Reconnect)")
