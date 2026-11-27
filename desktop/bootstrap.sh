#!/bin/zsh
# Sets up a shared copy of Courtside on a Mac with nothing installed, and repairs it on every launch.
#
# The packaged app (desktop/package.sh) runs this before starting the API:
#   bootstrap.sh <install-seed.json>
# The seed names the GitHub repository, branch and a read-only token. Everything lands in
# ~/Library/Application Support/Courtside: tools/ (uv, Python, Node, pinned and checksum-verified) and app/ (a snapshot
# of the repository with its own virtual environment). Each step is skipped when already done, so a normal launch takes
# a moment; a missing piece is put back. Progress lines start with "[courtside]" (the launch screen shows them as stages).
set -euo pipefail

SEED="${1:?usage: bootstrap.sh <install-seed.json>}"
SUPPORT="$HOME/Library/Application Support/Courtside"
APP_DIR="$SUPPORT/app"
TOOLS="$SUPPORT/tools"
WORK="$SUPPORT/tmp"

UV_VERSION="0.13.8"
NODE_VERSION="v24.16.0"
PYTHON_VERSION="3.13"
typeset -A UV_SHA=(
  aarch64 6b71028a6b904f2ae3340ef52e595512de807d06c0a20eaef2f692581b246558
  x86_64 a04c2ffeac28b2003a2c13caf538ab425fcd7def3e4a41571f4a8fb370a66af3
)
typeset -A NODE_SHA=(
  arm64 39189dab4eeb15706c424af0ac08a3044c9e48f7db12a7d77f6b7aafc7dd5df6
  x64 298b4c7b3cb80765c8703e42b90324a4ece3b6634947b89e769c3c980ab55185
)

log() { print -r -- "[courtside] $*"; }
fail() { print -r -- "[courtside] Setup failed: $*" >&2; exit 1; }

# Download to a file and check its SHA-256.
fetch() {
  local url="$1" out="$2" sha="$3"
  curl -fsSL --retry 3 --connect-timeout 20 -o "$out" "$url" || fail "couldn't download $url"
  [[ "$(shasum -a 256 "$out" | awk '{print $1}')" == "$sha" ]] || fail "checksum mismatch for $url"
}

seed() { plutil -extract "$1" raw -o - "$SEED" 2>/dev/null || true; }

mkdir -p "$TOOLS" "$WORK"
case "$(uname -m)" in
  arm64) UV_ARCH=aarch64; NODE_ARCH=arm64 ;;
  x86_64) UV_ARCH=x86_64; NODE_ARCH=x64 ;;
  *) fail "unsupported Mac processor $(uname -m)" ;;
esac

# 1. uv: installs Python and the packages.
UV="$TOOLS/uv/uv"
if [[ ! -x "$UV" ]] || [[ "$("$UV" --version 2>/dev/null | awk '{print $2}')" != "$UV_VERSION" ]]; then
  log "Downloading tools"
  fetch "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$UV_ARCH-apple-darwin.tar.gz" "$WORK/uv.tar.gz" "${UV_SHA[$UV_ARCH]}"
  rm -rf "$WORK/uv" "$TOOLS/uv" && mkdir -p "$WORK/uv" "$TOOLS/uv"
  tar -xzf "$WORK/uv.tar.gz" -C "$WORK/uv" --strip-components 1
  mv "$WORK/uv/uv" "$TOOLS/uv/uv"
  rm -rf "$WORK/uv" "$WORK/uv.tar.gz"
fi

# 2. Node: builds the site.
if [[ ! -x "$TOOLS/node/bin/node" ]] || [[ "$("$TOOLS/node/bin/node" --version 2>/dev/null)" != "$NODE_VERSION" ]]; then
  log "Downloading tools"
  NODE_NAME="node-$NODE_VERSION-darwin-$NODE_ARCH"
  fetch "https://nodejs.org/dist/$NODE_VERSION/$NODE_NAME.tar.gz" "$WORK/node.tar.gz" "${NODE_SHA[$NODE_ARCH]}"
  rm -rf "$WORK/$NODE_NAME" "$TOOLS/node"
  tar -xzf "$WORK/node.tar.gz" -C "$WORK"
  mv "$WORK/$NODE_NAME" "$TOOLS/node"
  rm -f "$WORK/node.tar.gz"
fi

# 3. The repository: the branch's latest snapshot, through GitHub's API with the read-only token.
if [[ ! -f "$APP_DIR/.local/install.json" ]]; then
  log "Downloading Courtside"
  OWNER="$(seed owner)"; REPO="$(seed repo)"; BRANCH="$(seed branch)"; TOKEN="$(seed token)"
  [[ -n "$OWNER" && -n "$REPO" ]] || fail "the installer is missing its repository details"
  BRANCH="${BRANCH:-main}"
  AUTH=()
  [[ -n "$TOKEN" ]] && AUTH=(-H "Authorization: Bearer $TOKEN")
  API="https://api.github.com/repos/$OWNER/$REPO"
  COMMIT="$(curl -fsSL --retry 3 "${AUTH[@]}" -H "Accept: application/vnd.github.sha" "$API/commits/$BRANCH")" \
    || fail "GitHub refused the download (the access token may have expired or been revoked)"
  curl -fsSL --retry 3 "${AUTH[@]}" -o "$WORK/courtside.tar.gz" "$API/tarball/$COMMIT" || fail "couldn't download Courtside"
  rm -rf "$APP_DIR.partial" && mkdir -p "$APP_DIR.partial"
  tar -xzf "$WORK/courtside.tar.gz" -C "$APP_DIR.partial" --strip-components 1
  rm -f "$WORK/courtside.tar.gz"
  mkdir -p "$APP_DIR.partial/.local"
  # Keep anything personal from an earlier install (watchlists, settings) when repairing.
  if [[ -d "$APP_DIR/.local" ]]; then cp -R "$APP_DIR/.local/." "$APP_DIR.partial/.local/"; fi
  print -r -- "{\"mode\": \"archive\", \"owner\": \"$OWNER\", \"repo\": \"$REPO\", \"branch\": \"$BRANCH\", \"token\": \"$TOKEN\", \"commit\": \"$COMMIT\"}" \
    > "$APP_DIR.partial/.local/install.json"
  chmod 600 "$APP_DIR.partial/.local/install.json"
  rm -rf "$APP_DIR" && mv "$APP_DIR.partial" "$APP_DIR"
fi

# 4. Python and the virtual environment (the API installs requirements.txt itself on start).
if [[ ! -x "$APP_DIR/venv/bin/python" ]]; then
  log "Setting up Python"
  export UV_PYTHON_INSTALL_DIR="$TOOLS/python"
  "$UV" python install "$PYTHON_VERSION" --quiet
  "$UV" venv --quiet --python "$PYTHON_VERSION" "$APP_DIR/venv"
  log "Installing packages"
  "$UV" pip install --quiet --python "$APP_DIR/venv/bin/python" -r "$APP_DIR/requirements.txt"
fi

# 5. Remember which files the snapshot installed (updates use it to remove deleted files), then the season data.
cd "$APP_DIR"
if [[ ! -f .local/install-files.json ]]; then
  ./venv/bin/python -m utility.install_source init
fi
if [[ ! -f .local/ncaa.sqlite ]]; then
  log "Loading the season data"
  # The snapshot lives on the repository's data branch (utility.data_branch); older snapshots came with the code.
  ./venv/bin/python -m utility.install_source data || [[ -f data/sqlite/manifest.json ]] || fail "couldn't download the season data"
  ./venv/bin/python -m utility.sqlite_sync restore
fi
rm -rf "$WORK"
log "Setup complete"
