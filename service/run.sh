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

docker run "$@" -d --name mutualmatch-api --network mutualmatch-net \
    -p 127.0.0.1:8000:8000 --env-file .env -e DATABASE_URL mutualmatch-api

cleanup() {
    docker stop mutualmatch-api >/dev/null 2>&1 || true
    docker rm mutualmatch-api >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

ready=false
for attempt in $(seq 1 60); do
    if docker exec mutualmatch-api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" 2>/dev/null; then
        ready=true
        break
    fi
    sleep 1
done
if [ "$ready" != true ]; then
    docker logs mutualmatch-api
    exit 1
fi
docker exec mutualmatch-api python seed.py --if-needed --limit 20 || \
    echo "Не удалось загрузить демоанкеты. Можно создать пользователей вручную."
echo "MutualMatch: http://localhost:8501"
docker run --rm --name mutualmatch-ui --network mutualmatch-net \
    -p 127.0.0.1:8501:8501 -e API_URL=http://mutualmatch-api:8000 \
    --health-cmd="python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health')\"" \
    mutualmatch-api streamlit run ui.py --server.address=0.0.0.0 --server.headless=true
