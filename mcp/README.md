# taiga-mcp

MCP-сервер, через который Claude Code работает с задачами Taiga (https://taiga.netsurfers.ru).

Инструменты: `list_projects`, `get_project`, `list_items` (фильтр по статусу, исполнителю, полнотекстовый поиск),
`get_item` (с подзадачами и комментариями), `create_item`, `update_item`, `add_comment`, `create_project`.
Типы элементов: `story` (карточки канбана), `task`, `issue` (баги), `epic`. Элемент адресуется номером `#ref` в проекте.

## Подключение

MCP работает от имени человека по **ключу приложения** Taiga: ключ не истекает и переживает смену пароля.
Секрет лежит вне конфига MCP:

```
# ~/.config/taiga-mcp/credentials.env
TAIGA_URL=https://taiga.netsurfers.ru
TAIGA_TOKEN=...
```

Выпустить или перевыпустить ключ (пароль нужен один раз и в файл не попадает):

```bash
TAIGA_USERNAME=tea TAIGA_PASSWORD=... uv run python issue_token.py
```

Ключ привязан к приложению «Claude Code MCP» (Django admin → Applications); отозвать — Django admin →
Application tokens. Без ключа клиент входит по `TAIGA_USERNAME` + `TAIGA_PASSWORD`.

Те же переменные можно передать через env — они важнее файла.

```bash
claude mcp add taiga --scope user -- uv run --directory C:/Workspace/iter-lucis/taiga/mcp taiga-mcp
```

## Проверка

`uv run python smoke_test.py` — живой прогон против Taiga: создаёт временный проект, проходит весь цикл
(история, подзадача, баг, смена статуса, комментарии, поиск, снятие исполнителя) и удаляет проект.

## Грабли

- Сеть до сервера местами теряет соединения — клиент повторяет подключение до 15 раз (запрос при этом ещё не ушёл).
- Проект, созданный через MCP, другим людям не виден, пока их не добавят участниками; добавлять по email —
  по `@username` Taiga пускает только тех, с кем уже есть общий проект.
- Правка передаёт `version` элемента: если кто-то поменял его между чтением и записью, Taiga ответит 400 — повторить.
