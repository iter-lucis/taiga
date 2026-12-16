"""MCP-сервер Taiga: проекты, истории, задачи, баги и эпики — смотреть, искать, создавать, править, комментировать."""

import logging
from typing import Literal

from mcp.server.mcpserver import MCPServer

from .client import TaigaClient, TaigaError

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = MCPServer("taiga")
_client: TaigaClient | None = None

ItemType = Literal["story", "task", "issue", "epic"]

# endpoint API, ключ статусов в карточке проекта, ключ истории, сегмент URL во фронте
KINDS = {
    "story": ("userstories", "us_statuses", "userstory", "us"),
    "task": ("tasks", "task_statuses", "task", "task"),
    "issue": ("issues", "issue_statuses", "issue", "issue"),
    "epic": ("epics", "epic_statuses", "epic", "epic"),
}


def client() -> TaigaClient:
    global _client
    if _client is None:
        _client = TaigaClient()
    return _client


def _project(project: str) -> dict:
    """Проект по slug, id или имени (без учёта регистра) — полная карточка со статусами и участниками."""
    c = client()
    if project.isdigit():
        return c.get(f"/projects/{project}")
    try:
        return c.get("/projects/by_slug", slug=project)
    except TaigaError:
        pass
    for p in c.get("/projects"):
        if p["name"].lower() == project.lower():
            return c.get(f"/projects/{p['id']}")
    raise TaigaError(f"Проект «{project}» не найден. Список — list_projects.")


def _status_id(proj: dict, kind: str, status: str) -> int:
    statuses = proj[KINDS[kind][1]]
    for s in statuses:
        if status.lower() in (s["name"].lower(), s["slug"].lower(), str(s["id"])):
            return s["id"]
    names = ", ".join(s["name"] for s in statuses)
    raise TaigaError(f"Статус «{status}» не найден. Есть: {names}")


def _member_id(proj: dict, who: str) -> int:
    who_l = who.lstrip("@").lower()
    for m in proj["members"]:
        if who_l in (m["username"].lower(), (m.get("full_name") or "").lower(), str(m["id"])):
            return m["id"]
    names = ", ".join(f"@{m['username']}" for m in proj["members"])
    raise TaigaError(f"Пользователь «{who}» не участник проекта. Участники: {names}")


def _by_ref(proj: dict, kind: str, ref: int) -> dict:
    return client().get(f"/{KINDS[kind][0]}/by_ref", ref=ref, project=proj["id"])


def _url(proj: dict, kind: str, ref: int) -> str:
    return f"{client().base_url}/project/{proj['slug']}/{KINDS[kind][3]}/{ref}"


def _who(info: dict | None) -> str | None:
    return f"@{info['username']}" if info else None


def _brief(proj: dict, kind: str, item: dict) -> dict:
    status = item.get("status_extra_info") or {}
    out = {
        "ref": item["ref"],
        "subject": item["subject"],
        "status": status.get("name"),
        "closed": item.get("is_closed", status.get("is_closed")),
        "assignee": _who(item.get("assigned_to_extra_info")),
        "tags": [t[0] if isinstance(t, list) else t for t in item.get("tags") or []],
        "url": _url(proj, kind, item["ref"]),
    }
    if kind == "task" and item.get("user_story_extra_info"):
        out["story_ref"] = item["user_story_extra_info"]["ref"]
    if item.get("due_date"):
        out["due_date"] = item["due_date"]
    if kind == "story" and item.get("swimlane"):
        out["swimlane"] = next((s["name"] for s in proj.get("swimlanes") or [] if s["id"] == item["swimlane"]), None)
    return out


@mcp.tool()
def list_projects() -> list[dict]:
    """Все проекты Taiga, доступные владельцу ключа: slug (им указывать проект в других инструментах), имя, описание."""
    return [
        {"slug": p["slug"], "name": p["name"], "description": (p.get("description") or "")[:200],
         "kanban": p.get("is_kanban_activated"), "scrum": p.get("is_backlog_activated")}
        for p in client().get("/projects")
    ]


@mcp.tool()
def get_project(project: str) -> dict:
    """Карточка проекта: участники, статусы по типам (story/task/issue/epic), типы/приоритеты/серьёзность багов, теги.

    project — slug, id или имя проекта.
    """
    p = _project(project)
    return {
        "slug": p["slug"],
        "name": p["name"],
        "description": p.get("description"),
        "url": f"{client().base_url}/project/{p['slug']}",
        "members": [{"username": f"@{m['username']}", "name": m.get("full_name"), "role": m.get("role_name")}
                    for m in p["members"]],
        "statuses": {kind: [{"name": s["name"], "closed": s["is_closed"]} for s in p[key]]
                     for kind, (_, key, _, _) in KINDS.items()},
        "issue_types": [t["name"] for t in p.get("issue_types", [])],
        "priorities": [t["name"] for t in p.get("priorities", [])],
        "severities": [t["name"] for t in p.get("severities", [])],
        "tags": list((p.get("tags_colors") or {}).keys()),
        "swimlanes": [s["name"] for s in p.get("swimlanes") or []],
    }


@mcp.tool()
def list_items(
    project: str,
    type: ItemType = "story",
    status: str | None = None,
    assignee: str | None = None,
    text: str | None = None,
    include_closed: bool = False,
    limit: int = 50,
) -> list[dict]:
    """Список элементов проекта: story (пользовательские истории — карточки канбана), task, issue (баги), epic.

    status — имя статуса; assignee — @username или имя; text — полнотекстовый поиск по теме, описанию, тегам и номеру.
    Закрытые по умолчанию скрыты (include_closed=True — показать). Самые свежие — первыми.
    """
    p = _project(project)
    params = {"project": p["id"]}
    if status:
        params["status"] = _status_id(p, type, status)
    if assignee:
        params["assigned_to"] = _member_id(p, assignee)
    if text:
        if type == "epic":
            raise TaigaError("Поиск по тексту для эпиков API Taiga не поддерживает — уберите text.")
        params["q"] = text
    items = client().get(f"/{KINDS[type][0]}", **params)
    if not include_closed and not status:
        items = [i for i in items if not i.get("is_closed", (i.get("status_extra_info") or {}).get("is_closed"))]
    items.sort(key=lambda i: i.get("modified_date") or "", reverse=True)
    return [_brief(p, type, i) for i in items[:limit]]


@mcp.tool()
def get_item(project: str, ref: int, type: ItemType = "story") -> dict:
    """Полная карточка по номеру (#ref): описание, статус, исполнитель, теги, срок, связи и комментарии."""
    p = _project(project)
    item = _by_ref(p, type, ref)
    out = _brief(p, type, item)
    out.update({
        "type": type,
        "description": item.get("description") or "",
        "author": _who(item.get("owner_extra_info")),
        "created": item.get("created_date"),
        "modified": item.get("modified_date"),
    })
    c = client()
    if type == "story":
        out["tasks"] = [_brief(p, "task", t) for t in c.get("/tasks", project=p["id"], user_story=item["id"])]
        if item.get("epics"):
            out["epics"] = [{"ref": e["ref"], "subject": e["subject"]} for e in item["epics"]]
    if type == "epic":
        out["stories"] = [{"ref": s["ref"], "subject": s["subject"]}
                          for s in c.get(f"/epics/{item['id']}/related_userstories")]
    if type == "issue":
        for key, catalog in (("type", "issue_types"), ("priority", "priorities"), ("severity", "severities")):
            out[key] = next((x["name"] for x in p.get(catalog, []) if x["id"] == item.get(key)), None)
    history = c.get(f"/history/{KINDS[type][2]}/{item['id']}")
    out["comments"] = [
        {"author": _who(h.get("user")), "date": h["created_at"], "text": h["comment"]}
        for h in sorted(history, key=lambda h: h["created_at"])  # Taiga отдаёт новые первыми
        if h.get("comment") and not h.get("delete_comment_date")
    ]
    return out


def _fields(p: dict, type: str, status, assignee, tags, due_date, swimlane) -> dict:
    body = {}
    if swimlane:
        if type != "story":
            raise TaigaError("swimlane — только для story")
        body["swimlane"] = _named(p.get("swimlanes") or [], swimlane, "Полоса")
    if status:
        body["status"] = _status_id(p, type, status)
    if assignee is not None:
        uid = _member_id(p, assignee) if assignee else None
        body["assigned_to"] = uid
        if type == "story":
            body["assigned_users"] = [uid] if uid else []
    if tags is not None:
        body["tags"] = tags
    if due_date is not None:
        body["due_date"] = due_date or None
    return body


def _named(items: list[dict], name: str, what: str) -> int:
    for i in items:
        if i["name"].lower() == name.lower():
            return i["id"]
    raise TaigaError(f"{what} «{name}» не найден. Есть: {', '.join(i['name'] for i in items)}")


@mcp.tool()
def create_item(
    project: str,
    subject: str,
    type: ItemType = "story",
    description: str = "",
    status: str | None = None,
    assignee: str | None = None,
    tags: list[str] | None = None,
    due_date: str | None = None,
    story_ref: int | None = None,
    epic_ref: int | None = None,
    issue_type: str | None = None,
    priority: str | None = None,
    severity: str | None = None,
    swimlane: str | None = None,
) -> dict:
    """Создать элемент. type: story (карточка канбана), task, issue (баг), epic.

    description — Markdown. status — имя статуса (иначе статус по умолчанию). assignee — @username.
    swimlane — для story: полоса доски по имени из get_project (иначе полоса по умолчанию).
    due_date — YYYY-MM-DD. story_ref — для task: номер истории-родителя. epic_ref — для story: добавить в эпик.
    issue_type / priority / severity — только для issue, по именам из get_project.
    """
    p = _project(project)
    body = {"project": p["id"], "subject": subject, "description": description}
    body.update(_fields(p, type, status, assignee, tags, due_date, swimlane))
    if story_ref is not None:
        if type != "task":
            raise TaigaError("story_ref — только для task")
        body["user_story"] = _by_ref(p, "story", story_ref)["id"]
    if type == "issue":
        if issue_type:
            body["type"] = _named(p["issue_types"], issue_type, "Тип")
        if priority:
            body["priority"] = _named(p["priorities"], priority, "Приоритет")
        if severity:
            body["severity"] = _named(p["severities"], severity, "Серьёзность")
    c = client()
    item = c.post(f"/{KINDS[type][0]}", body)
    if epic_ref is not None:
        if type != "story":
            raise TaigaError("epic_ref — только для story")
        epic = _by_ref(p, "epic", epic_ref)
        c.post(f"/epics/{epic['id']}/related_userstories", {"epic": epic["id"], "user_story": item["id"]})
    return _brief(p, type, c.get(f"/{KINDS[type][0]}/{item['id']}"))


@mcp.tool()
def update_item(
    project: str,
    ref: int,
    type: ItemType = "story",
    subject: str | None = None,
    description: str | None = None,
    status: str | None = None,
    assignee: str | None = None,
    tags: list[str] | None = None,
    due_date: str | None = None,
    comment: str | None = None,
    swimlane: str | None = None,
) -> dict:
    """Изменить элемент по номеру. Передавайте только то, что меняется. swimlane — перенести story в полосу.

    assignee="" — снять исполнителя; due_date="" — убрать срок; tags заменяет список тегов целиком.
    comment — добавить комментарий в том же изменении.
    """
    p = _project(project)
    item = _by_ref(p, type, ref)
    body = _fields(p, type, status, assignee, tags, due_date, swimlane)
    if subject is not None:
        body["subject"] = subject
    if description is not None:
        body["description"] = description
    if comment:
        body["comment"] = comment
    if not body:
        raise TaigaError("Нечего менять: передайте хотя бы одно поле")
    body["version"] = item["version"]  # оптимистичная блокировка Taiga: чужая правка между чтением и записью → 400
    updated = client().patch(f"/{KINDS[type][0]}/{item['id']}", body)
    return _brief(p, type, updated)


@mcp.tool()
def add_comment(project: str, ref: int, text: str, type: ItemType = "story") -> dict:
    """Добавить комментарий (Markdown) к элементу по номеру."""
    p = _project(project)
    item = _by_ref(p, type, ref)
    client().patch(f"/{KINDS[type][0]}/{item['id']}", {"comment": text, "version": item["version"]})
    return {"ok": True, "url": _url(p, type, ref)}


@mcp.tool()
def create_project(name: str, description: str = "", kanban: bool = True, members: list[str] | None = None) -> dict:
    """Создать проект. kanban=True — шаблон «Канбан», False — «Скрам» (бэклог и спринты).

    members — кого сразу добавить участниками, лучше по email: закрытый проект видят только участники.
    По @username Taiga пускает только тех, с кем уже есть общий проект.
    """
    c = client()
    templates = c.get("/project-templates")
    want = "kanban" if kanban else "scrum"
    template = next((t for t in templates if t["slug"] == want), templates[0])
    p = c.post("/projects", {"name": name, "description": description or name, "creation_template": template["id"]})
    p = c.get(f"/projects/{p['id']}")
    role = p["roles"][0]["id"] if p.get("roles") else None
    added = []
    for who in members or []:
        c.post("/memberships", {"project": p["id"], "role": role, "username": who.lstrip("@")})
        added.append(who)
    return {"slug": p["slug"], "name": p["name"], "url": f"{c.base_url}/project/{p['slug']}", "members_added": added}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
