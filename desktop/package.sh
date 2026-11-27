#!/bin/zsh
# Packages Courtside for a friend: desktop/dist/Courtside.dmg.
#
#   desktop/package.sh
#
# The app inside sets itself up on first launch (Python, Node, this repository's latest snapshot and data) and then
# keeps itself updated from the same GitHub branch as yours. Because the repository is private, the installer carries a
# fine-grained GitHub token with read-only access to it. Put the token in desktop/.read-token (never committed) or
# COURTSIDE_READ_TOKEN. Create it at https://github.com/settings/personal-access-tokens/new:
#   Repository access: Only select repositories -> this repository
#   Permissions: Contents: Read-only (Metadata: Read-only is added automatically)
# Anyone with the installer can read the repository with it; revoke it on that page to cut every shared copy off.
#
# Options (environment): COURTSIDE_BRANCH (main), COURTSIDE_PORT (4310).
set -euo pipefail

DESKTOP="${0:A:h}"
REPO="${DESKTOP:h}"
DIST="$DESKTOP/dist"
BRANCH="${COURTSIDE_BRANCH:-main}"
TOKEN="${COURTSIDE_READ_TOKEN:-}"
[[ -z "$TOKEN" && -f "$DESKTOP/.read-token" ]] && TOKEN="$(tr -d '[:space:]' < "$DESKTOP/.read-token")"
[[ -n "$TOKEN" ]] || { echo "No read-only token: put one in desktop/.read-token or COURTSIDE_READ_TOKEN (see the top of this script)." >&2; exit 1; }

REMOTE="$(git -C "$REPO" remote get-url origin)"
SLUG="${${REMOTE#*github.com[:/]}%.git}"
OWNER="${SLUG%%/*}"; NAME="${SLUG#*/}"
API="https://api.github.com/repos/$OWNER/$NAME"
AUTH=(-H "Authorization: Bearer $TOKEN" -H "X-GitHub-Api-Version: 2022-11-28")

echo "Checking the token against $OWNER/$NAME@$BRANCH"
code="$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" "$API")"
[[ "$code" == 200 ]] || { echo "The token can't read $OWNER/$NAME (HTTP $code). Check its repository access and Contents permission." >&2; exit 1; }
# The friend's copy runs whatever is on the branch: it must already have the installer support.
code="$(curl -s -o /dev/null -w '%{http_code}' "${AUTH[@]}" "$API/contents/utility/install_source.py?ref=$BRANCH")"
[[ "$code" == 200 ]] || { echo "$BRANCH on GitHub doesn't have utility/install_source.py yet. Commit and push this work first." >&2; exit 1; }
# The token ships inside the installer, so it must not be able to write. The repository's "permissions" field shows the
# owner's access, not the token's, so probe instead: ask to create a branch at a commit that doesn't exist. A read-only
# token is refused (403); one that can write gets "invalid commit" (422). Either way nothing is created.
code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "${AUTH[@]}" "$API/git/refs" \
  -d '{"ref": "refs/heads/courtside-permission-probe", "sha": "0000000000000000000000000000000000000000"}')"
[[ "$code" == 403 || "$code" == 404 ]] || { echo "That token can write to the repository (HTTP $code). Use a read-only token: it ships inside the installer." >&2; exit 1; }

"$DESKTOP/build.sh" --portable
APP="$DESKTOP/build/portable/Courtside.app"
SEED="$APP/Contents/Resources/install-seed.json"
print -r -- "{\"owner\": \"$OWNER\", \"repo\": \"$NAME\", \"branch\": \"$BRANCH\", \"token\": \"$TOKEN\"}" > "$SEED"
codesign --force --deep --sign - "$APP" >/dev/null

STAGE="$DESKTOP/build/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE" "$DIST"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cat > "$STAGE/Read me first.txt" <<'README'
Courtside

1. Drag Courtside onto the Applications folder.
2. Open Applications and double-click Courtside. macOS says it can't check it for malicious software, because it
   isn't from the App Store. Click Done, then open System Settings > Privacy & Security, scroll down, and click
   "Open Anyway" next to Courtside. (On older macOS: right-click Courtside, choose Open, then Open.)
3. The first launch sets everything up (about five minutes on a good connection). After that it opens in seconds and
   updates itself.

Optional: Pivot reports need your own Claude API key. Add it in Courtside > Settings.
README
rm -f "$DIST/Courtside.dmg"
hdiutil create -quiet -volname "Courtside" -srcfolder "$STAGE" -ov -format UDZO "$DIST/Courtside.dmg"
rm -rf "$STAGE"
echo "Built $DIST/Courtside.dmg ($(du -h "$DIST/Courtside.dmg" | cut -f1))"
