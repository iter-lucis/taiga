"""Живая проверка MCP против Taiga: временный проект, полный цикл, проект удаляется.

uv run python smoke_test.py
"""

import time

from taiga_mcp import server as s

name = f"MCP smoke {int(time.time())}"
proj = s.create_project(name, "Временный проект проверки MCP — удаляется сам", kanban=True)
slug = proj["slug"]
try:
    c = s.client()
    pid = c.get("/projects/by_slug", slug=slug)["id"]
    for lane in ("Баги", "Задачи"):
        c.post("/swimlanes", {"project": pid, "name": lane})
    info = s.get_project(slug)
    assert any(m["username"] == "@tea" for m in info["members"]), info["members"]
    assert info["swimlanes"] == ["Баги", "Задачи"], info["swimlanes"]
    statuses = [x["name"] for x in info["statuses"]["story"]]

    story = s.create_item(slug, "Проверка истории", description="**жирный** текст", assignee="@tea", tags=["mcp"])
    assert story["assignee"] == "@tea" and story["tags"] == ["mcp"], story
    task = s.create_item(slug, "Подзадача", type="task", story_ref=story["ref"])
    assert task["story_ref"] == story["ref"], task
    issue = s.create_item(slug, "Баг для проверки", type="issue", priority=info["priorities"][-1])

    moved = s.update_item(slug, story["ref"], status=statuses[1], comment="Взял в работу")
    assert moved["status"] == statuses[1], moved
    s.add_comment(slug, story["ref"], "второй комментарий")
    full = s.get_item(slug, story["ref"])
    assert [c["text"] for c in full["comments"]] == ["Взял в работу", "второй комментарий"], full["comments"]
    assert full["tasks"][0]["ref"] == task["ref"] and "жирный" in full["description"], full

    unassigned = s.update_item(slug, story["ref"], assignee="")
    assert unassigned["assignee"] is None, unassigned
    found = s.list_items(slug, text="Проверка")
    assert [i["ref"] for i in found] == [story["ref"]], found
    assert s.get_item(slug, issue["ref"], type="issue")["priority"] == info["priorities"][-1]
    bug = s.create_item(slug, "Баг на доске", swimlane="Баги", tags=["баг"])
    assert bug["swimlane"] == "Баги", bug
    assert s.update_item(slug, bug["ref"], swimlane="Задачи")["swimlane"] == "Задачи"
    assert any(p["slug"] == slug for p in s.list_projects())
    print("OK:", slug, "— все проверки прошли")
finally:
    c = s.client()
    c.request("DELETE", f"/projects/{c.get('/projects/by_slug', slug=slug)['id']}")
    print("Временный проект удалён")
