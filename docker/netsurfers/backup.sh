#!/usr/bin/env bash
# Ночной бэкап Taiga: дамп базы + вложения (том media). Хранение — 14 дней.
# Запускает taiga-backup.service; руками: sudo systemctl start taiga-backup.service
set -euo pipefail
umask 077  # в дампе — вся база Taiga, читать только root

TAIGA_DIR="${TAIGA_DIR:-/opt/taiga/docker}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/taiga}"
KEEP_DAYS="${KEEP_DAYS:-14}"
stamp="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"
cd "$TAIGA_DIR"

# База: custom-формат, восстанавливается pg_restore.
docker compose exec -T taiga-db pg_dump -U taiga -d taiga -Fc > "$BACKUP_DIR/taiga-db-$stamp.dump.tmp"
mv "$BACKUP_DIR/taiga-db-$stamp.dump.tmp" "$BACKUP_DIR/taiga-db-$stamp.dump"

# Вложения: том media читаем через одноразовый контейнер, без остановки Taiga.
media_volume="$(docker compose config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["volumes"]["taiga-media-data"]["name"])')"
docker run --rm -v "$media_volume":/media:ro -v "$BACKUP_DIR":/out alpine \
	tar -czf "/out/taiga-media-$stamp.tar.gz.tmp" -C /media .
mv "$BACKUP_DIR/taiga-media-$stamp.tar.gz.tmp" "$BACKUP_DIR/taiga-media-$stamp.tar.gz"

find "$BACKUP_DIR" -name 'taiga-*' -mtime +"$KEEP_DAYS" -delete
echo "Бэкап готов: $BACKUP_DIR/*-$stamp.*"
