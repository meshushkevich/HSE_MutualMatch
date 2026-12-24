#!/bin/sh
set -eu
cd "$(dirname "$0")"

python3 init_env.py
POSTGRES_PASSWORD=$(sed -n 's/^POSTGRES_PASSWORD=//p' .env)
: "${POSTGRES_PASSWORD:?Заполните POSTGRES_PASSWORD в .env}"
export POSTGRES_PASSWORD
export DATABASE_URL="postgresql+psycopg://mutualmatch:$POSTGRES_PASSWORD@mutualmatch-db:5432/mutualmatch"

docker build -f Dockerfile -t mutualmatch-api ..
docker network inspect mutualmatch-net >/dev/null 2>&1 || docker network create mutualmatch-net

# Повторный запуск сохраняет прежний контейнер базы и его данные.
if docker container inspect mutualmatch-db >/dev/null 2>&1; then
    docker start mutualmatch-db
else
    docker run -d --name mutualmatch-db --network mutualmatch-net \
        -e POSTGRES_PASSWORD -e POSTGRES_DB=mutualmatch -e POSTGRES_USER=mutualmatch \
        -v mutualmatch-postgres:/var/lib/postgresql/data postgres:16-alpine
fi

for attempt in $(seq 1 60); do
    if docker exec mutualmatch-db pg_isready -h 127.0.0.1 -U mutualmatch -d mutualmatch >/dev/null; then
        break
    fi
    if [ "$attempt" -eq 60 ]; then
        echo "База не готова. Проверьте docker logs mutualmatch-db" >&2
        exit 1
    fi
    sleep 1
done

# Подключаем существующий CSV только для чтения.
set --
if [ -f ../speed-dating.csv ]; then
    set -- -v "$(cd .. && pwd)/speed-dating.csv:/service/speed-dating.csv:ro"
fi

exec docker run "$@" --rm --name mutualmatch-api --network mutualmatch-net \
    -p 127.0.0.1:8000:8000 --env-file .env \
    -e DATABASE_URL mutualmatch-api
