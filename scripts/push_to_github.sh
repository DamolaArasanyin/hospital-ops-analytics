#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# push_to_github.sh - create the GitHub repo (if needed) and push this project.
#
# Usage:
#   GITHUB_TOKEN=ghp_xxx ./scripts/push_to_github.sh hospital-ops-analytics
#   GITHUB_TOKEN=ghp_xxx ./scripts/push_to_github.sh my-repo --private
#
# The token needs the "repo" scope (classic) or Contents + Administration:read
# permission (fine-grained) to create a repository and push to it.
# Prefer `gh auth login` + `gh repo create --source=. --push` if you have the CLI.
# ---------------------------------------------------------------------------
set -euo pipefail

REPO_NAME="${1:-hospital-ops-analytics}"
VISIBILITY="${2:---public}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -z "${GITHUB_TOKEN:-}" ]; then
  echo "GITHUB_TOKEN is not set." >&2
  echo "Create a token at https://github.com/settings/tokens and re-run:" >&2
  echo "  GITHUB_TOKEN=ghp_xxx $0 $REPO_NAME" >&2
  exit 1
fi

# who am I?
API_USER="$(curl -sS -H "Authorization: Bearer $GITHUB_TOKEN" \
  -H "Accept: application/vnd.github+json" https://api.github.com/user \
  | python -c 'import json,sys; print(json.load(sys.stdin)["login"])')"
echo "==> authenticated as $API_USER"

# create the repo if it does not exist yet
HTTP_CODE="$(curl -sS -o /tmp/gh_repo.json -w '%{http_code}' \
  -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/$API_USER/$REPO_NAME")"
if [ "$HTTP_CODE" = "404" ]; then
  echo "==> creating repository $API_USER/$REPO_NAME"
  curl -sS -X POST -H "Authorization: Bearer $GITHUB_TOKEN" \
    -H "Accept: application/vnd.github+json" https://api.github.com/user/repos \
    -d "{\"name\":\"$REPO_NAME\",\"private\":$([ "$VISIBILITY" = "--private" ] && echo true || echo false),\"description\":\"Hospital operations analytics: MySQL star schema, SQL analysis, pandas EDA and an automated HTML report\"}" \
    >/dev/null
else
  echo "==> repository already exists"
fi

# commit anything outstanding
git add -A
if ! git diff --cached --quiet; then
  git commit -m "chore: sync before push"
fi

git branch -M main
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "https://$API_USER:$GITHUB_TOKEN@github.com/$API_USER/$REPO_NAME.git"
else
  git remote add origin "https://$API_USER:$GITHUB_TOKEN@github.com/$API_USER/$REPO_NAME.git"
fi

git push -u origin main
git remote set-url origin "https://github.com/$API_USER/$REPO_NAME.git"   # drop the token from .git/config

echo
echo "Pushed to https://github.com/$API_USER/$REPO_NAME"
