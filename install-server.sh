#!/usr/bin/env bash
# Install (or update) ParcelHub on a Linux server with Docker.
#
#   curl -fsSL https://raw.githubusercontent.com/Moriel-Malinski/parcel-hub/main/install-server.sh | bash
#
# - Code and data live in /opt/parcelhub (data in /opt/parcelhub/data).
# - Runs in Docker, restarts by itself, starts on boot.
# - Listens on 127.0.0.1 only: nothing is opened to the internet.
# - If Tailscale is on this server, publishes it inside your tailnet only, over HTTPS.
# - Safe to run again: updates and keeps your data.
#
# Options: APP_DIR=/opt/parcelhub  PARCELHUB_PORT=8787
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/parcelhub}"
PORT="${PARCELHUB_PORT:-8787}"
REPO="https://github.com/Moriel-Malinski/parcel-hub"

say() { printf '\n\033[1;33m==> %s\033[0m\n' "$*"; }
[ "$(id -u)" = 0 ] || { echo "Please run as root (or with sudo)."; exit 1; }

if ! command -v docker >/dev/null 2>&1; then
  say "Installing Docker"
  curl -fsSL https://get.docker.com | sh
fi
docker compose version >/dev/null 2>&1 || { echo "Docker Compose plugin is missing (apt-get install docker-compose-plugin)."; exit 1; }
command -v git >/dev/null 2>&1 || { apt-get update -qq && apt-get install -y -qq git; }

if ss -ltn "( sport = :$PORT )" | grep -q LISTEN && ! docker ps --format '{{.Names}}' | grep -qx parcelhub; then
  echo "Port $PORT is already in use on this server. Run again with another port: PARCELHUB_PORT=8788 bash install-server.sh"
  exit 1
fi

say "Getting ParcelHub into $APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull -q --ff-only || echo "(git pull skipped; one-click updates from the app still work)"
elif [ -f "$APP_DIR/run.py" ]; then
  echo "ParcelHub is already here. Keeping it."
else
  git clone -q --depth 1 "$REPO" "$APP_DIR"
fi
mkdir -p "$APP_DIR/data" "$APP_DIR/custom_carriers"
chmod 700 "$APP_DIR/data"

say "Starting the container"
cd "$APP_DIR"
PARCELHUB_PORT=$PORT docker compose up -d --build
sleep 5
docker ps --format '{{.Names}} {{.Status}}' | grep parcelhub || { docker compose logs --tail 40; exit 1; }

URL=""
if command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then
  say "Publishing inside your Tailscale network (HTTPS)"
  HTTPS_PORT=443
  CURRENT=$(tailscale serve status 2>/dev/null || true)
  if [ -n "$CURRENT" ] && ! echo "$CURRENT" | grep -q "127.0.0.1:$PORT" && echo "$CURRENT" | grep -q "proxy"; then
    HTTPS_PORT=8443   # something else already uses 443 here; don't take it over
  fi
  if tailscale serve --bg --https=$HTTPS_PORT "http://127.0.0.1:$PORT" >/tmp/ph-serve.log 2>&1; then
    NAME=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
    [ -n "$NAME" ] && URL="https://$NAME$([ "$HTTPS_PORT" = 443 ] || echo ":$HTTPS_PORT")"
  else
    cat /tmp/ph-serve.log
    echo "Tailscale serve needs approval: open the link above, allow it, then run this script again."
  fi
else
  echo "Tailscale isn't running on this server, so ParcelHub is only reachable on 127.0.0.1:$PORT here."
  echo "Install it: curl -fsSL https://tailscale.com/install.sh | sh && tailscale up"
fi

say "Done"
[ -n "$URL" ] && echo "Open on your phone or computer (with Tailscale on):  $URL"
if [ -f "$APP_DIR/data/setup-code.txt" ]; then
  echo "First run - setup code: $(cat "$APP_DIR/data/setup-code.txt")"
  echo "(Or move your existing data here instead: see docs/SERVER.md.)"
fi
echo "Logs: cd $APP_DIR && docker compose logs -f      Restart: docker compose restart"
