#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# bootstrap_db.sh - make a MySQL-compatible server available for the pipeline.
#
#   ./scripts/bootstrap_db.sh docker     # MySQL 8 via docker compose (default)
#   ./scripts/bootstrap_db.sh rootless   # MariaDB binary tarball, no root/no docker
#   ./scripts/bootstrap_db.sh check      # just verify connectivity
#
# The rootless mode downloads the official MariaDB tarball into .dbstack/,
# initialises a datadir and starts the server on 127.0.0.1:3306 as the current
# user. Useful in sandboxes/CI images where you have no privileges.
# ---------------------------------------------------------------------------
set -euo pipefail

MODE="${1:-docker}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STACK_DIR="$ROOT_DIR/.dbstack"
DB_NAME="${MYSQL_DATABASE:-hospital_ops}"
DB_USER="${MYSQL_USER:-analyst}"
DB_PASS="${MYSQL_PASSWORD:-analyst_pw}"
DB_PORT="${MYSQL_PORT:-3306}"
MARIADB_VERSION="${MARIADB_VERSION:-11.4.5}"

check() {
  python - <<'PY'
from src.config import SETTINGS
from src.db import scalar
print("connected:", scalar("SELECT VERSION()"), "| database:", SETTINGS.database)
PY
}

case "$MODE" in
  docker)
    docker compose up -d --wait
    echo "MySQL 8 ready on localhost:${DB_PORT}"
    ;;

  rootless)
    case "$(uname -m)" in
      x86_64) PLATFORM="x86_64" ;;
      aarch64|arm64) PLATFORM="aarch64" ;;
      *) echo "unsupported architecture: $(uname -m)" >&2; exit 1 ;;
    esac
    STEM="mariadb-${MARIADB_VERSION}-linux-systemd-${PLATFORM}"
    BASE="$STACK_DIR/$STEM"

    mkdir -p "$STACK_DIR"
    if [ ! -d "$BASE" ]; then
      echo "==> downloading ${STEM}.tar.gz"
      curl -sSLo "$STACK_DIR/${STEM}.tar.gz" \
        "https://archive.mariadb.org/mariadb-${MARIADB_VERSION}/bintar-linux-systemd-${PLATFORM}/${STEM}.tar.gz"
      tar xzf "$STACK_DIR/${STEM}.tar.gz" -C "$STACK_DIR"
    fi

    # libaio is not always present; ship a private copy if the loader misses it
    LIBAIO_DIR="$STACK_DIR/libaio/usr/lib/x86_64-linux-gnu"
    if [ ! -f "$LIBAIO_DIR/libaio.so.1t64" ]; then
      echo "==> fetching libaio (private copy)"
      mkdir -p "$STACK_DIR/libaio"
      curl -sSLo "$STACK_DIR/libaio.deb" \
        "https://deb.debian.org/debian/pool/main/liba/libaio/libaio1t64_0.3.113-8%2Bb1_amd64.deb"
      dpkg-deb -x "$STACK_DIR/libaio.deb" "$STACK_DIR/libaio"
      ln -sf libaio.so.1t64 "$LIBAIO_DIR/libaio.so.1"
    fi
    export LD_LIBRARY_PATH="$LIBAIO_DIR:${LD_LIBRARY_PATH:-}"

    mkdir -p "$STACK_DIR/data" "$STACK_DIR/run" "$STACK_DIR/tmp"
    if [ ! -d "$STACK_DIR/data/mysql" ]; then
      echo "==> initialising datadir"
      "$BASE/scripts/mariadb-install-db" --no-defaults --basedir="$BASE" \
        --datadir="$STACK_DIR/data" --auth-root-authentication-method=normal \
        --skip-test-db >/dev/null
    fi

    if ! "$BASE/bin/mariadb-admin" --no-defaults --socket="$STACK_DIR/run/mysqld.sock" ping >/dev/null 2>&1; then
      echo "==> starting mariadbd"
      nohup "$BASE/bin/mariadbd" --no-defaults --basedir="$BASE" \
        --datadir="$STACK_DIR/data" --socket="$STACK_DIR/run/mysqld.sock" \
        --pid-file="$STACK_DIR/run/mysqld.pid" --port="$DB_PORT" \
        --bind-address=127.0.0.1 --tmpdir="$STACK_DIR/tmp" --skip-name-resolve \
        --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci \
        --log-error="$STACK_DIR/run/error.log" >/dev/null 2>&1 &
      for _ in $(seq 1 60); do
        "$BASE/bin/mariadb-admin" --no-defaults --socket="$STACK_DIR/run/mysqld.sock" ping >/dev/null 2>&1 && break
        sleep 1
      done
    fi

    "$BASE/bin/mariadb" --no-defaults -uroot --socket="$STACK_DIR/run/mysqld.sock" <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${DB_PASS}';
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${DB_PASS}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'127.0.0.1';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL
    echo "MariaDB ready on 127.0.0.1:${DB_PORT} (datadir: $STACK_DIR/data)"
    ;;

  check)
    check
    exit 0
    ;;

  *)
    echo "usage: $0 [docker|rootless|check]" >&2
    exit 1
    ;;
esac

cd "$ROOT_DIR" && check
