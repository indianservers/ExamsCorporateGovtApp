#!/bin/sh
set -eu
docker compose -f docker-compose.production.yml run --rm api alembic upgrade head
docker compose -f docker-compose.production.yml up -d --build
docker compose -f docker-compose.production.yml ps
