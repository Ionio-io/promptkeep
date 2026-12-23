"""The hub's web pages, for its admins: who is connected, and what they stored.

Pages present what a ``reader`` function returns and change things through
``store``, like the CLI. Signing in takes an admin token, which then travels in
a cookie no script can read and no other site can make a browser send. Being an
ordinary token, it is revoked like one, and that signs its browser out.

Everything shown was written by other people or by Claude. The templates escape
it, and the content security policy allows no script or style but our own files.

The look is that of Ionio's internal software; ``static/style.css`` says where it
comes from.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.staticfiles import StaticFiles

from . import install, reader, store
from .transcript import MAIN_FILE

_TEMPLATES = Path(__file__).parent / "templates"
_STATIC = Path(__file__).parent / "static"

_COOKIE = "promptkeep_admin"
_COOKIE_SECONDS = 30 * 24 * 60 * 60
_MAX_FORM = 64 * 1024

# Long enough for somebody to get round to it.
_INVITE_DAYS = 3

# The CRM's hues for people, in its order.
_HUES = ("orange", "yellow", "green", "blue", "purple", "pink", "red")

_IMAGES = ("image/png", "image/jpeg", "image/gif", "image/webp")
_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; "
    "font-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
}


class _SignedOut(Exception):
    """The browser holds no working admin token."""


# --- signing in ------------------------------------------------------------------------


def _admin(request: Request) -> str:
    """The admin token this browser signed in with. Needs a database connection."""
    token = request.cookies.get(_COOKIE, "")
    principal = store.authenticate(token)
    if principal is None or principal.scope != "admin":
        raise _SignedOut
    return token


def _form_key(token: str) -> str:
    """What every form must carry: a page of another site can't know it."""
    return hmac.new(token.encode(), b"promptkeep form", hashlib.sha256).hexdigest()


async def _form(request: Request) -> dict[str, str]:
    """The fields of a submitted form, bounded in size."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > _MAX_FORM:
            raise store.HubError("too_large", "that form is too large", 413)
    fields = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
    return {name: values[-1].strip() for name, values in fields.items()}


# --- how things are written ------------------------------------------------------------


def _when(moment: str | None) -> str:
    """A stored time to the minute, in UTC."""
    return moment[:16].replace("T", " ") if moment else ""


def _tone(name: str) -> str:
    """The hue a person keeps, worked out as the CRM does, so it is the same in both."""
    number = 0
    for character in name:
        number = (number * 31 + ord(character)) % 2**32
    return _HUES[number % len(_HUES)]


def _initials(name: str) -> str:
    """The letters on a person's mark: of their first and last name."""
    words = name.split()
    return "".join(word[0] for word in words[:1] + words[1:][-1:]).upper() or "?"


def _slug(name: str) -> str:
    """An identity's slug for a person's name: "Ann Lee" is ann-lee."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:63]


def _here(request: Request, **changes: str | None) -> str:
    """This page's address with some query parameters set, or removed with None."""
    query = {**request.query_params, **changes}
    return "?" + urlencode({name: value for name, value in query.items() if value})


def _talk(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A conversation as it is shown: what was said, and between that Claude's steps, folded up."""
    parts: list[dict[str, Any]] = []
    for row in rows:
        if row["kind"] in ("prompt", "reply"):
            parts.append({"message": row})
            continue

        # Claude often withholds its thinking, and then there is nothing to show.
        if row["kind"] == "thinking" and not row["text"]:
            continue

        # Everything else joins the fold it follows, or starts one.
        labels = {
            "tool_use": f"Used {row['tool_name'] or 'a tool'}",
            "tool_result": "Result",
            "thinking": "Thinking",
        }
        if not parts or "steps" not in parts[-1]:
            parts.append({"steps": []})
        parts[-1]["steps"].append({**row, "label": labels.get(row["kind"], "Notice")})

    # A fold says what is in it: how much, and which tools.
    for part in parts:
        if steps := part.get("steps"):
            tools = dict.fromkeys(row["tool_name"] for row in steps if row["tool_name"])
            count = f"{len(steps)} step{'s' if len(steps) != 1 else ''}"
            part["label"] = f"{count}: {', '.join(tools)}" if tools else count
    return parts


# --- pages -----------------------------------------------------------------------------


def add_routes(app: FastAPI, url: str | None) -> None:
    """Serve the pages. ``url`` is the hub's own address, for install commands."""
    templates = Jinja2Templates(directory=str(_TEMPLATES))
    templates.env.filters["when"] = _when
    templates.env.filters["tone"] = _tone
    templates.env.filters["initials"] = _initials
    templates.env.globals["here"] = _here

    # A new release gives its files new addresses, so a browser never mixes old and new.
    contents = b"".join(path.read_bytes() for path in sorted(_STATIC.iterdir()) if path.is_file())
    version = hashlib.sha256(contents).hexdigest()[:12]
    templates.env.globals["asset"] = lambda name: f"/ui/{name}?v={version}"
    app.mount("/ui", StaticFiles(directory=_STATIC))

    def page(request: Request, name: str, status: int = 200, **values: Any) -> Response:
        """Render a template under the headers every page has."""
        return templates.TemplateResponse(
            request, name, values, status_code=status, headers=_HEADERS
        )

    def failure(request: Request, detail: str, status: int, key: str) -> Response:
        """A page that says what went wrong."""
        return page(request, "hub_error.html", status, detail=detail, form_key=key)

    def everybody() -> dict[str, str]:
        """The name of every identity, by slug."""
        return {row["slug"]: row["name"] for row in reader.identities(None)["items"]}

    def show(request: Request, name: str, read: Callable[[], dict[str, Any] | None]) -> Response:
        """A page for an admin; ``read`` gathers what it shows from one moment of the hub."""
        with store.connection():
            key = _form_key(_admin(request))
            try:
                with store.snapshot():
                    values = read()
                    names = everybody()
            except ValueError as error:
                return failure(request, str(error), 400, key)
        if values is None:
            return failure(request, "There is nothing here, or not any more.", 404, key)
        return page(request, name, form_key=key, names=names, **values)

    async def change(request: Request, work: Callable[[dict[str, str], str], Response]) -> Response:
        """Carry out a submitted form: only an admin's, and only from one of our pages."""
        fields = await _form(request)

        def checked() -> Response:
            """Prove who is asking, then do it, on one thread."""
            with store.connection():
                key = _form_key(_admin(request))
                if not hmac.compare_digest(fields.get("key", "").encode(), key.encode()):
                    return failure(request, "That form is out of date. Try again.", 403, key)
                try:
                    return work(fields, key)
                except store.HubError as error:
                    return failure(request, error.detail, error.status, key)

        return await run_in_threadpool(checked)

    def person(slug: str) -> dict[str, Any] | None:
        """One identity with its machines and latest sessions."""
        found = [row for row in reader.identities(slug)["items"] if row["slug"] == slug]
        if not found:
            return None
        return {
            "active": "people",
            "person": found[0],
            "devices": reader.devices(slug)["items"],
            "sessions": reader.sessions(slug, limit=10)["items"],
        }

    def invite(request: Request, slug: str, key: str) -> Response:
        """A person's page with a fresh install command, which is shown only this once."""
        code = store.new_pairing_code(slug, _INVITE_DAYS * 24 * 60)
        command = install.command(install.address_of(request, url), code)
        about = {"form_key": key, "names": everybody(), **(person(slug) or {})}
        return page(request, "hub_person.html", command=command, days=_INVITE_DAYS, **about)

    @app.exception_handler(_SignedOut)
    async def signed_out(request: Request, error: _SignedOut) -> Response:
        """Ask for the token."""
        return RedirectResponse("/login", status_code=303, headers=_HEADERS)

    @app.get("/login")
    def login_page(request: Request) -> Response:
        """Where an admin signs in."""
        return page(request, "hub_login.html")

    @app.post("/login")
    async def login(request: Request) -> Response:
        """Trade an admin token for a cookie that holds it."""
        token = (await _form(request)).get("token", "")

        def proven() -> bool:
            """Whether it is a live admin token."""
            with store.connection():
                principal = store.authenticate(token)
                return principal is not None and principal.scope == "admin"

        if not await run_in_threadpool(proven):
            return page(request, "hub_login.html", 403, wrong=True)
        answer = RedirectResponse("/", status_code=303, headers=_HEADERS)
        secure = install.address_of(request, url).startswith("https://")
        answer.set_cookie(
            _COOKIE,
            token,
            max_age=_COOKIE_SECONDS,
            httponly=True,
            samesite="strict",
            secure=secure,
        )
        return answer

    @app.post("/logout")
    async def logout(request: Request) -> Response:
        """Forget the token in this browser."""

        def work(fields: dict[str, str], key: str) -> Response:
            """Drop the cookie."""
            answer = RedirectResponse("/login", status_code=303, headers=_HEADERS)
            answer.delete_cookie(_COOKIE)
            return answer

        return await change(request, work)

    # --- people

    @app.get("/")
    def people(request: Request) -> Response:
        """Everybody, with whether their machines are recording."""

        def read() -> dict[str, Any]:
            """Machines go with their person."""
            machines: dict[str, list[dict[str, Any]]] = {}
            for device in reader.devices(None)["items"]:
                machines.setdefault(device["identity"], []).append(device)
            found = reader.identities(None)["items"]
            return {"active": "people", "people": found, "machines": machines}

        return show(request, "hub_people.html", read)

    @app.post("/people")
    async def add_person(request: Request) -> Response:
        """Create a person and show the command to send them."""

        def work(fields: dict[str, str], key: str) -> Response:
            """The slug follows from the name."""
            name = fields.get("name", "")
            slug = _slug(name)
            if not slug:
                raise store.HubError(
                    "bad_identity", "A name needs at least one letter a-z or digit."
                )
            store.add_identity(slug, name)
            return invite(request, slug, key)

        return await change(request, work)

    @app.get("/people/{slug}")
    def person_page(request: Request, slug: str) -> Response:
        """One person: their machines and latest sessions."""
        return show(request, "hub_person.html", lambda: person(slug))

    @app.post("/people/{slug}/invite")
    async def invite_person(request: Request, slug: str) -> Response:
        """Another install command, for another machine or because the last one ran out."""
        return await change(request, lambda fields, key: invite(request, slug, key))

    @app.post("/people/{slug}/devices/{token}/revoke")
    async def revoke(request: Request, slug: str, token: int) -> Response:
        """Cut a machine off. What it sent stays."""

        def work(fields: dict[str, str], key: str) -> Response:
            """Only a machine of this person; admin tokens are not for this button."""
            if token in [device["token"] for device in reader.devices(slug)["items"]]:
                store.revoke_token(token)
            return RedirectResponse(f"/people/{slug}", status_code=303, headers=_HEADERS)

        return await change(request, work)

    # --- what they stored

    def listing(request: Request, read: Callable[..., reader.Listing]) -> dict[str, Any]:
        """A filtered page of sessions or prompts. An empty form field is no filter."""
        names = ("identity", "project", "q", "since", "until", "cursor")
        given = {name: request.query_params.get(name) for name in names}
        filters = {name: value for name, value in given.items() if value}
        return {"filters": filters, **read(None, **filters)}

    @app.get("/sessions")
    def sessions(request: Request) -> Response:
        """Sessions, newest activity first."""
        return show(
            request,
            "hub_sessions.html",
            lambda: {"active": "sessions", **listing(request, reader.sessions)},
        )

    @app.get("/prompts")
    def prompts(request: Request) -> Response:
        """What people typed, newest first."""
        return show(
            request,
            "hub_prompts.html",
            lambda: {"active": "prompts", **listing(request, reader.prompts)},
        )

    @app.get("/sessions/{key}")
    def session(request: Request, key: str) -> Response:
        """One session as a conversation: the main transcript, or a sub-agent's by path."""
        path = request.query_params.get("path") or MAIN_FILE
        after = request.query_params.get("after") or None

        def read() -> dict[str, Any] | None:
            """None if there is no such session, or no such transcript in it."""
            about = reader.session(None, key)
            if about is None or path not in [file["path"] for file in about["files"]]:
                return None
            found = reader.messages(None, key, path=path, after=after)
            return {
                "active": "sessions",
                "about": about,
                "path": path,
                "parts_of_talk": _talk(found["items"]),
                "next_cursor": found["next_cursor"],
                "images": _IMAGES,
            }

        return show(request, "hub_session.html", read)

    @app.get("/sessions/{key}/blobs/{sha256}")
    def blob(request: Request, key: str, sha256: str) -> Response:
        """An image or file of a session. Only real images are shown, the rest is a download."""
        with store.connection():
            form_key = _form_key(_admin(request))
            found = reader.blob(None, key, sha256)
        if found is None:
            return failure(request, "There is no such file.", 404, form_key)
        path = store.blob_path(found.sha256)
        with open(path, "rb") as file:
            sniffed = store.sniff(file.read(16))
        inline = sniffed in _IMAGES
        return FileResponse(
            path,
            media_type=sniffed if inline else "application/octet-stream",
            filename=PurePosixPath(found.path).name or found.sha256,
            content_disposition_type="inline" if inline else "attachment",
            headers={**_HEADERS, "Content-Security-Policy": "sandbox"},
        )

    @app.post("/sessions/{key}/move")
    async def move(request: Request, key: str) -> Response:
        """Give a session, and what follows, to somebody else."""

        def work(fields: dict[str, str], form_key: str) -> Response:
            """It may have another key there."""
            moved = store.move_session(key, fields.get("identity", ""))
            return RedirectResponse(f"/sessions/{moved.key}", status_code=303, headers=_HEADERS)

        return await change(request, work)

    @app.post("/sessions/{key}/delete")
    async def delete(request: Request, key: str) -> Response:
        """Delete a session for good."""

        def work(fields: dict[str, str], form_key: str) -> Response:
            """Back to the list, where it no longer is."""
            store.delete_session(key)
            return RedirectResponse("/sessions", status_code=303, headers=_HEADERS)

        return await change(request, work)
