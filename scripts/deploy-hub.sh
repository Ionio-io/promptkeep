#!/usr/bin/env bash
# Ships this checkout's hub to a server over SSH and (re)starts it there.
#
#   scripts/deploy-hub.sh my-server             an SSH host, from ~/.ssh/config
#
# On the server, under /srv/promptkeep: app/ (the code, replaced each time), data/ (everything
# people sent; never touched), backup/ and .env (see deploy/hub/env.example). Needs Docker with
# compose there. The web proxy is not touched: docs/hub/DEPLOY.md has the block to add to it once.
set -euo pipefail
host=${1:?Usage: scripts/deploy-hub.sh <ssh-host>}
dir=/srv/promptkeep
cd "$(dirname "$0")/.."

# Say what is going live; it is whatever this folder holds.
files=(Dockerfile .dockerignore pyproject.toml README.md LICENSE src deploy/hub)
changes=$(git status --porcelain -- "${files[@]}")
echo "Shipping $(git rev-parse --short HEAD)${changes:+ plus uncommitted changes} to $host:$dir"

# Only what the image is built from. A half-sent archive must not replace the running code.
git ls-files -co --exclude-standard -z -- "${files[@]}" |
    COPYFILE_DISABLE=1 tar --no-xattrs --null -czf - -T - |
    ssh "$host" "
        set -e
        mkdir -p $dir/data $dir/backup
        chown 10001:10001 $dir/data $dir/backup
        chmod 700 $dir/data $dir/backup
        rm -rf $dir/app.new
        mkdir $dir/app.new
        tar -xzf - -C $dir/app.new
        test -f $dir/app.new/Dockerfile
        test -f $dir/.env || { echo 'Missing $dir/.env: see deploy/hub/env.example'; exit 1; }
        rm -rf $dir/app
        mv $dir/app.new $dir/app
    "

# Build while the old one still serves, back up, keep the old image, then swap.
ssh "$host" "
    set -e
    cd $dir/app
    compose() { HUB_DIR=$dir docker compose --env-file $dir/.env -f deploy/hub/compose.yml \"\$@\"; }
    if docker image inspect promptkeep-hub >/dev/null 2>&1; then
        docker tag promptkeep-hub promptkeep-hub:previous
    fi
    compose build --quiet
    if [ -n \"\$(docker ps -q -f name=^promptkeep-hub\$)\" ]; then
        docker exec promptkeep-hub promptkeep hub backup /backup/latest
    fi
    compose up -d --wait
"

# Through the proxy, as a browser would.
url=$(ssh "$host" "sed -n 's/^HUB_URL=//p' $dir/.env")
code=$(curl -s -o /dev/null -m 20 -w '%{http_code}' "$url/login" || true)
if [ "$code" != 200 ]; then
    echo "The hub runs, but $url/login answered $code. Is the proxy set up for it? See docs/hub/DEPLOY.md" >&2
    exit 1
fi
echo "Live at $url"
