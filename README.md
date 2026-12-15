# Taiga (iter-lucis)

Трекер задач компании — self-hosted [Taiga](https://taiga.io) на https://taiga.netsurfers.ru.
Монорепозиторий: код апстрима лежит здесь целиком, чтобы править его (тёмная тема и т. п.)
и при этом подтягивать обновления Taiga.

| Папка | Откуда | Что |
|---|---|---|
| `back/` | [taigaio/taiga-back](https://github.com/taigaio/taiga-back) | бэкенд (Django) |
| `front/` | [taigaio/taiga-front](https://github.com/taigaio/taiga-front) | фронт (AngularJS) |
| `docker/` | [taigaio/taiga-docker](https://github.com/taigaio/taiga-docker) | compose-стек + наш прод-оверлей |

Пока прод крутится на официальных образах (`taigaio/*`, версии закреплены
в `docker/docker-compose.netsurfers.yml`). Когда в `front/` или `back/` появятся свои правки,
образ собирается из этой папки и подставляется в оверлей вместо официального.

## Обновить код из апстрима

Апстримы подключены через `git subtree --squash`: история апстрима схлопнута в один коммит на импорт.

```bash
git subtree pull --prefix back   https://github.com/taigaio/taiga-back   main --squash
git subtree pull --prefix front  https://github.com/taigaio/taiga-front  main --squash
git subtree pull --prefix docker https://github.com/taigaio/taiga-docker main --squash
```

Конфликт с нашими правками разрешается как обычный merge. Апстримный `docker/.env`
у нас переименован в `docker/.env.example` — если апстрим его поменял, перенести правку туда.

## Прод (cloud.ru, `/opt/taiga`)

- `/opt/taiga` — клон этого репозитория, стек запускается из `/opt/taiga/docker`.
- `docker/.env` — только на сервере (секреты, `chmod 600`), шаблон — `docker/.env.example`. Сверх шаблона:
  `TAIGA_SCHEME=https`, `TAIGA_DOMAIN=taiga.netsurfers.ru`, `WEBSOCKETS_SCHEME=wss`, `ENABLE_TELEMETRY=False`,
  случайные `SECRET_KEY` / `POSTGRES_PASSWORD` / `RABBITMQ_PASS` / `RABBITMQ_ERLANG_COOKIE` и две строки:
  ```
  COMPOSE_PROJECT_NAME=taiga
  COMPOSE_FILE=docker-compose.yml:docker-compose.netsurfers.yml
  ```
- Оверлей `docker/docker-compose.netsurfers.yml`: без портов на хосте (опубликованный порт docker
  обходит ufw), `taiga-gateway` в сети `edge`, лимиты памяти, `restart: unless-stopped`.
- Наружу отдаёт общий edge-Caddy: сайт-блок `docker/netsurfers/taiga.caddy` → `/opt/edge/conf/sites/taiga.caddy`.
- Почта не настроена (`EMAIL_BACKEND=console`): пользователей заводит админ, письма не уходят.
- Публичная регистрация выключена (по умолчанию Taiga).
- Бэкап: `docker/netsurfers/backup.sh` (дамп базы + том вложений, 14 дней в `/var/backups/taiga`),
  systemd `taiga-backup.timer` в 03:50 MSK — юниты в `docker/netsurfers/`, ставятся в `/etc/systemd/system/`.

Выкатка изменений:

```bash
cd /opt/taiga && sudo git pull && cd docker && sudo docker compose pull && sudo docker compose up -d
```

Админка Django — `https://taiga.netsurfers.ru/admin/`. Команды manage.py:
`cd /opt/taiga/docker && sudo docker compose exec taiga-back python manage.py <команда>`.

Восстановление из бэкапа:

```bash
cd /opt/taiga/docker
sudo docker compose stop taiga-back taiga-async
sudo docker compose exec -T taiga-db pg_restore -U taiga -d taiga --clean --if-exists < /var/backups/taiga/taiga-db-<stamp>.dump
sudo docker run --rm -v taiga_taiga-media-data:/media -v /var/backups/taiga:/in alpine tar -xzf /in/taiga-media-<stamp>.tar.gz -C /media
sudo docker compose start taiga-back taiga-async
```

## MCP для Claude Code

`mcp/` — MCP-сервер для работы с задачами Taiga из Claude Code (см. `mcp/README.md`).
