"""One command that connects a laptop: ``curl -fsSL https://hub/i/CODE | sh``.

The script it fetches installs the Claude Code plugin and pairs it with the code
in the address. Fetching it proves nothing and uses nothing up: a chat app that
previews the link must not burn the code, and an unknown one gets the same
script, so the route can't be used to try codes. Only ``/v1/pair`` decides.
"""

from __future__ import annotations

import re
import shlex
from string import Template
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, Response

from . import store

# Where `claude plugin` finds the plugin unless the hub is told otherwise.
PLUGIN_SOURCE = "Mercity-AI/promptkeep"

_CODE = re.compile(r"[A-Za-z0-9]{4}-?[A-Za-z0-9]{4}")
_LOCAL = ("localhost", "127.0.0.1", "::1")

# All of it is one function called on the last line, so that a download cut
# short runs nothing. Commands don't read stdin: that is the script itself.
_SCRIPT = Template(r"""#!/bin/sh
# Installs the promptkeep plugin for Claude Code and connects this computer to
# $hub
set -u

fail() {
    echo "promptkeep: $$1" >&2
    exit 1
}

main() {
    hub=$hub
    code=$code
    source=$source

    case "$$(uname -s)" in
        Darwin | Linux) ;;
        *) fail "this works on macOS, Linux, and Windows inside WSL." ;;
    esac

    # Its usual places too: a fresh install may not be on the PATH yet.
    claude=
    for candidate in "$$(command -v claude)" "$$HOME/.local/bin/claude" "$$HOME/.claude/local/claude"; do
        if [ -x "$$candidate" ]; then
            claude=$$candidate
            break
        fi
    done
    [ -n "$$claude" ] || fail "Claude Code was not found. Install it, then run this again."

    echo "Installing the promptkeep plugin..."
    "$$claude" plugin marketplace add "$$source" </dev/null >/dev/null 2>&1
    # Adding one that is there already fetches nothing, so always ask for the latest.
    "$$claude" plugin marketplace update promptkeep </dev/null >/dev/null 2>&1 ||
        fail "could not add the plugin's source, $$source."
    said=$$("$$claude" plugin install promptkeep@promptkeep </dev/null 2>&1) ||
        fail "could not install the plugin: $$said"
    "$$claude" plugin update promptkeep@promptkeep </dev/null >/dev/null 2>&1

    # The plugin's own launcher does the pairing, from wherever it was put.
    folder=$$("$$claude" plugin list --json </dev/null | tr -d '\n' | tr '{' '\n' |
        grep '"promptkeep@promptkeep"' |
        sed -n 's/.*"installPath": *"\([^"]*\)".*/\1/p' | head -n 1)
    [ -f "$$folder/scripts/launch.sh" ] || fail "the plugin was installed but could not be found."

    said=$$(sh "$$folder/scripts/launch.sh" setup "$$hub" "$$code"$consent </dev/null 2>&1)
    case "$$said" in
        Paired.*) ;;
        *) fail "this computer was not connected. $$said" ;;
    esac

    echo "$$said"
    echo
    echo "Done. Restart Claude Code if it is open."
    echo "To pause recording at any time, type /promptkeep:pause in Claude Code,"
    echo "or /promptkeep:pause chat for only the chat you are in."
}

main
""")


def command(url: str, code: str) -> str:
    """The line to run on a laptop."""
    return f"curl -fsSL {url.rstrip('/')}/i/{code} | sh"


def script(url: str, code: str, source: str) -> str:
    """The installer for one code. Everything put into it is quoted for the shell."""
    # The plugin refuses to send a token in the clear unless it is told to.
    address = urlsplit(url)
    plain = address.scheme == "http" and address.hostname not in _LOCAL
    return _SCRIPT.substitute(
        hub=shlex.quote(url),
        code=shlex.quote(code),
        source=shlex.quote(source),
        consent=" --allow-http" if plain else "",
    )


def address_of(request: Request, url: str | None) -> str:
    """How laptops reach this hub: as configured, or as this request did."""
    return (url or str(request.base_url)).rstrip("/")


def add_routes(app: FastAPI, url: str | None, source: str) -> None:
    """Serve the installer. Needs no token: the code in the address is the secret."""

    @app.get("/i/{code}")
    def installer(request: Request, code: str) -> Response:
        """The install script for a pairing code, whether or not the code is any good."""
        address = address_of(request, url)
        if not _CODE.fullmatch(code) or not re.fullmatch(r"[\w.:/\[\]~%-]+", address):
            raise store.HubError("not_found", "that is not an install address", 404)
        return PlainTextResponse(
            script(address, code, source), headers={"Cache-Control": "no-store"}
        )
