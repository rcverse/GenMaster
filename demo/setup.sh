#!/usr/bin/env bash
# Off-camera setup for one clip: a fresh demo folder with the prepared files.
# Usage: demo/setup.sh GENMASTER_BINARY [CLIP]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="${DEMO_ROOT:-/tmp/caffeine-review}"
PORT="${DEMO_PORT:-8799}"
MODEL="${DEMO_MODEL:-gemini-3.1-flash-lite}"

rm -rf "$ROOT"
mkdir -p "$ROOT/bin" "$ROOT/.zdot"
cp "$HERE/zshrc" "$ROOT/.zdot/.zshrc"
ln -s "$1" "$ROOT/bin/genmaster"
cp "$HERE/data/abstracts.csv" "$HERE/schema.json" "$ROOT/"
if [[ "${2:-}" == hero ]]; then
  # Guided setup chooses these files from the working directory.
  cp "$HERE/prompts/screen-v2.txt" "$ROOT/screen.txt"
  exit 0
fi

mkdir -p "$ROOT/prompts"
cp "$HERE"/prompts/*.txt "$ROOT/prompts/"
cd "$ROOT"
gm() { GEMINI_API_KEY=demo-key "$ROOT/bin/genmaster" --output jsonl --no-input "$@" >/dev/null; }
gm project create review --data abstracts.csv
for version in v1 v2; do
  gm recipe create review "$version" --prompt-mode default \
    --prompt-instructions "prompts/screen-$version.txt" --field title --field abstract \
    --structured-output --schema schema.json --api-format gemini --model "$MODEL" \
    --base-url "http://127.0.0.1:$PORT" --api-key-env GEMINI_API_KEY --concurrency 2
done
