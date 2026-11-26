#!/usr/bin/env bash
# Build the report locally and publish index.html + screen.csv to the gh-pages branch.
# GitHub Pages serves that branch. Run manually or via the systemd timer from homebox-setup.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PAGES="$ROOT/.pages"                 # git worktree checked out on gh-pages
REMOTE="${PAGES_REMOTE:-origin}"

echo "== build $(date)"
mkdir -p site
"$ROOT/.venv/bin/python" -m cycle_scanner --quiet --out site/index.html --csv site/screen.csv

# Don't publish a broken report (e.g. Yahoo blocked us and the screen is empty).
grep -q "What season is the economy in" site/index.html
if ! grep -q "passed quality gates" site/index.html; then
  echo "screen section missing - not publishing"; exit 1
fi

git fetch -q "$REMOTE" gh-pages 2>/dev/null || true
if [ ! -d "$PAGES/.git" ] && [ ! -f "$PAGES/.git" ]; then
  if git show-ref --verify --quiet "refs/remotes/$REMOTE/gh-pages"; then
    git worktree add -q -B gh-pages "$PAGES" "$REMOTE/gh-pages"
  else
    git worktree add -q --detach "$PAGES"
    (cd "$PAGES" && git checkout -q --orphan gh-pages && git rm -rqf . >/dev/null)
  fi
fi

cd "$PAGES"
if git show-ref --verify --quiet "refs/remotes/$REMOTE/gh-pages"; then
  git reset -q --hard "$REMOTE/gh-pages"
fi
cp "$ROOT/site/index.html" "$ROOT/site/screen.csv" .
touch .nojekyll
git add -A
if git diff --cached --quiet; then echo "no changes"; exit 0; fi
git -c user.name="cycle-scanner" -c user.email="cycle-scanner@localhost" commit -qm "Report $(date +%F)"
git push -q "$REMOTE" gh-pages
echo "== published $(date)"
