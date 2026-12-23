#!/usr/bin/env bash
# Render demo clips against the local demo server. Spends nothing and reads no real key.
# Usage: demo/render.sh [CLIP...]   (default: every clip)
# DEMO_THEME=light|dark picks the colours (default light); outputs are named by theme.
# GENMASTER_BIN chooses the genmaster executable; the default is this checkout's .venv.
set -euo pipefail
cd "$(dirname "$0")"
BIN="${GENMASTER_BIN:-$(cd .. && pwd)/.venv/bin/genmaster}"
PORT="${DEMO_PORT:-8799}"
THEME="${DEMO_THEME:-light}"
mkdir -p out
cp "tapes/themes/$THEME.tape" out/theme.tape
[ "$#" -gt 0 ] || set -- hero compare safety

for clip in "$@"; do
  case "$clip" in
    hero)
      delay=0.9
      printf 'Type@5ms "http://127.0.0.1:%d"\n' "$PORT" > out/local.tape
      ;;
    tutorial) delay=0.1 ;;
    compare) delay=0.3 ;;
    safety) delay=1.2 ;;
    *) echo "unknown clip: $clip" >&2; exit 2 ;;
  esac
  python3 -I server.py --port "$PORT" --delay "$delay" &
  server=$!
  trap 'kill "$server" 2>/dev/null || true' EXIT
  sleep 1
  kill -0 "$server"
  if [[ "$clip" == tutorial ]]; then
    env -u OPENAI_API_KEY GEMINI_API_KEY=demo-key python3 -I tutorial.py "$BIN" "$PORT"
  else
    env -u GEMINI_API_KEY -u OPENAI_API_KEY DEMO_PORT="$PORT" ./setup.sh "$BIN" "$clip"
    env -u GEMINI_API_KEY -u OPENAI_API_KEY -u NO_COLOR TERM=xterm-256color COLORTERM=truecolor \
      DEMO_THEME="$THEME" \
      timeout 300 vhs "tapes/$clip.tape"
    for file in out/"$clip"*.gif out/"$clip"*.webm out/"$clip"-*.png; do
      case "$file" in *-light.*|*-dark.*) ;; *) mv "$file" "${file%%.*}-$THEME.${file#*.}" ;; esac
    done
  fi
  kill "$server" 2>/dev/null || true
  wait "$server" 2>/dev/null || true
  echo "rendered $clip"
done
