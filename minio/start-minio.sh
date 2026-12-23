#!/usr/bin/env bash
# S3-compatible object store (MinIO) for the SeBS-style benchmarks.
#
# Usage:
#   ./start-minio.sh          Start MinIO if it is not running, and load the benchmark inputs.
#   ./start-minio.sh stop     Stop it (the stored objects are kept in ./data).
#
# Listens on MINIO_HOST:MINIO_PORT, and MinIO always adds 127.0.0.1 on the same port. The default
# host address, 172.18.0.1, is the one the benchmarks already use for the web server: lambda
# containers cannot reach 127.0.0.1. The port is not 9011 so that hl-eval's MinIO (127.0.0.1:9011)
# can run at the same time.
# The keys are made on first use and saved in minio.env (not committed).
# Do not move this folder under benchmarks/webserver: start.sh publishes that one over HTTP.
#
# Settings (environment): MINIO_HOST, MINIO_PORT (first start only), MINIO_CPUS (e.g. 0,1; default: no pinning).
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
ENV_FILE="$DIR/minio.env"
DATA_DIR="$DIR/data"
NAME="herac-minio"
# The archived MinIO release SeBS uses.
IMAGE="spcleth/serverless-benchmarks:minio-reproducibility-archive-RELEASE.2024-07-16T23-46-41Z@sha256:0690741e2e0b571163bd8971ecd390d7ae13a019709d7d715ebd9a64b3d2d17e"

if [[ "${1:-start}" == "stop" ]]; then
    docker stop "$NAME" >/dev/null 2>&1 && echo "MinIO stopped." || echo "MinIO was not running."
    exit 0
elif [[ "${1:-start}" != "start" ]]; then
    echo "Usage: $0 [start|stop]" >&2
    exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
    # Names must not contain digits: the replayer only replaces {{NAME}} made of letters and "_".
    (umask 077; cat > "$ENV_FILE" <<EOF
MINIO_ADDRESS=${MINIO_HOST:-172.18.0.1}:${MINIO_PORT:-9021}
MINIO_BUCKET=sebs-benchmarks-local
MINIO_ACCESS_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(10))')
MINIO_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(20))')
EOF
    )
    echo "Wrote $ENV_FILE (new keys)."
fi
source "$ENV_FILE"

healthy() { curl -sf -m 2 -o /dev/null "http://$MINIO_ADDRESS/minio/health/live"; }

if [[ -n "$(docker ps -q --filter "name=^${NAME}$")" ]] && healthy; then
    echo "MinIO is already running on $MINIO_ADDRESS."
else
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    mkdir -p "$DATA_DIR"
    # Host networking keeps docker-proxy out of the data path. The keys go through the environment,
    # not the command line. Runs as this user so that ./data stays ours.
    MINIO_ROOT_USER="$MINIO_ACCESS_KEY" MINIO_ROOT_PASSWORD="$MINIO_SECRET_KEY" \
    docker run -d --rm --name "$NAME" --network host --user "$(id -u):$(id -g)" \
        ${MINIO_CPUS:+--cpuset-cpus "$MINIO_CPUS"} \
        -e MINIO_ROOT_USER -e MINIO_ROOT_PASSWORD -e MINIO_BROWSER=off \
        -v "$DATA_DIR:/data" \
        "$IMAGE" server /data --address "$MINIO_ADDRESS" >/dev/null
    for _ in $(seq 40); do healthy && break; sleep 0.5; done
    if ! healthy; then
        echo "MinIO did not start on $MINIO_ADDRESS:" >&2
        docker logs "$NAME" 2>&1 | tail -10 >&2
        exit 1
    fi
    echo "MinIO started on $MINIO_ADDRESS."
fi

python3 "$DIR/minio_objects.py" load
