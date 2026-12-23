"""The hub's pages and its installer: who gets in, what a form may do, what is escaped."""

import re
import sqlite3
import subprocess

import pytest
from fastapi.testclient import TestClient
from transcripts import IMAGE, Transcript, enroll, send

from promptkeep.hub import install, reader, store, ui
from promptkeep.hub.app import create_app

EVIL = "<script>alert(1)</script>"
URL = "https://hub.example.com"


@pytest.fixture
def ann(tmp_path):
    """An open hub on which Ann stored one session; the principal of their laptop."""
    store.open_hub(tmp_path / "hub")
    who = enroll("ann")
    said = Transcript()
    text = {"type": "text", "text": f"fix the login {EVIL}"}
    send(who, [said.user([text, IMAGE]), said.tool(input={"command": "ls"}), said.reply("Done.")])
    yield who
    store.close_hub()


@pytest.fixture
def visitor(ann):
    """A browser that has not signed in."""
    with TestClient(create_app(url=URL), base_url=URL) as client:
        yield client


@pytest.fixture
def admin(visitor):
    """A browser that has."""
    page = visitor.post("/login", data={"token": store.mint_token("admin")})
    assert page.status_code == 200 and "People" in page.text
    return visitor


def crm_tone(name):
    """The CRM's ``toneFor``, in its own terms: a 32-bit hash over its hues but grey and brown."""
    tones = ["gray", "brown", "orange", "yellow", "green", "blue", "purple", "pink", "red"]
    total = 0
    for letter in name:
        total = (total * 31 + ord(letter)) & 0xFFFFFFFF
    palette = [tone for tone in tones if tone not in ("gray", "brown")]
    return palette[total % len(palette)]


def form_key(client):
    """The hidden field of every form."""
    return re.search(r'name="key" value="(\w+)"', client.get("/").text)[1]


def only_session():
    """The key of the one stored session."""
    return reader.sessions(None)["items"][0]["key"]


def test_pages_are_for_admins(visitor):
    """No token, a wrong one and other scopes all end at the login page."""
    key = only_session()
    for url in ("/", "/people/ann", "/sessions", "/prompts", f"/sessions/{key}"):
        answer = visitor.get(url, follow_redirects=False)
        assert (answer.status_code, answer.headers["location"]) == (303, "/login")
    assert visitor.post("/people", data={"name": "Eve"}, follow_redirects=False).status_code == 303
    for token in ("nonsense", "", store.mint_token("read", "ann")):
        assert visitor.post("/login", data={"token": token}).status_code == 403
        assert not visitor.cookies
    assert [row["slug"] for row in reader.identities(None)["items"]] == ["ann"]


def test_the_cookie_and_the_headers(visitor):
    """No script reads it, no other site sends it, and revoking the token ends it."""
    token = store.mint_token("admin")
    answer = visitor.post("/login", data={"token": token}, follow_redirects=False)
    cookie = answer.headers["set-cookie"].lower()
    assert all(word in cookie for word in ("httponly", "samesite=strict", "secure"))
    assert "script-src 'self'" in visitor.get("/").headers["content-security-policy"]

    (row,) = [row for row in reader.tokens(None)["items"] if row["scope"] == "admin"]
    store.revoke_token(row["id"])
    assert visitor.get("/", follow_redirects=False).status_code == 303


def test_forms_need_their_key(admin):
    """The cookie alone changes nothing."""
    key = only_session()
    for url in ("/people", "/people/ann/invite", f"/sessions/{key}/delete", "/logout"):
        assert admin.post(url, data={"name": "Eve", "key": "nope"}).status_code == 403
    assert only_session() == key


def test_adding_a_person_gives_a_command_that_pairs(admin):
    """The code in it works days later than one from the command line."""
    page = admin.post("/people", data={"name": "Ben Lee", "key": form_key(admin)}).text
    code = re.search(rf"curl -fsSL {URL}/i/([\w-]+) \| sh", page)[1]
    paired = store.pair(code, {"id": "bbbbbbbb-0000-4000-8000-000000000001", "name": "desk"})
    assert (paired.identity.slug, paired.identity.name) == ("ben-lee", "Ben Lee")
    assert "desk: </span>Recording" in admin.get("/").text
    for name in ("Ben Lee", "!!!"):
        assert admin.post("/people", data={"name": name, "key": form_key(admin)}).status_code >= 400


def test_paused_and_disconnected_laptops(admin, ann):
    """A pause shows; disconnecting stops the token, and only one of that person's."""
    store.set_paused(ann, "2026-01-01T10:00:00Z")
    assert "laptop: </span>Paused" in admin.get("/").text
    store.set_paused(ann, None)
    assert ">Recording<" in admin.get("/people/ann").text

    everyone = {row["scope"]: row["id"] for row in reader.tokens(None)["items"]}
    form = {"key": form_key(admin)}
    admin.post(f"/people/ann/devices/{everyone['admin']}/revoke", data=form)
    assert admin.get("/", follow_redirects=False).status_code == 200
    admin.post(f"/people/ann/devices/{everyone['ingest']}/revoke", data=form)
    assert reader.devices(None)["items"] == []
    assert "Not connected" in admin.get("/").text


def test_reading_a_session(admin):
    """The conversation, escaped, with its image; lists find it by what was typed."""
    key = only_session()
    page = admin.get(f"/sessions/{key}").text
    assert "Done." in page and "Used Bash" in page
    assert EVIL not in page and "&lt;script&gt;" in page
    image = admin.get(re.search(r'<img src="(/sessions/[^"]+)"', page)[1])
    assert image.headers["content-type"] == "image/png"

    for url in ("/sessions", "/prompts"):
        assert key in admin.get(f"{url}?q=login&identity=ann&since=&project=").text
        assert key not in admin.get(f"{url}?q=nowhere").text
        assert EVIL not in admin.get(url).text
        assert admin.get(f"{url}?since=nonsense").status_code == 400
        assert admin.get(f"{url}?cursor=nonsense").status_code == 400
    assert admin.get("/sessions/nope").status_code == 404
    assert admin.get("/people/nobody").status_code == 404
    assert admin.get(f"/sessions/{key}/blobs/nope").status_code == 404


def test_people_look_as_they_do_in_the_crm():
    """The same hue for the same name, and the initials of their first and last name."""
    for name in ("Ann", "Ben Lee", "Zoë"):
        assert ui._tone(name) == crm_tone(name)
    assert [ui._initials(name) for name in ("Ann", "Ben van Lee", "")] == ["A", "BL", "?"]


def test_the_stylesheet_and_what_it_needs(visitor):
    """All reachable without signing in, as the login page uses them, and all complete."""
    files = re.findall(r'(?:href|src)="(/ui/[^"]+)"', visitor.get("/login").text)
    assert len(files) >= 3
    style = visitor.get("/ui/style.css").text
    fonts = [f"/ui/{name}" for name in re.findall(r'url\("([^"]+)"\)', style)]
    for url in (*files, *fonts):
        assert visitor.get(url).status_code == 200, url
    assert visitor.get("/ui/%2e%2e/ui.py").status_code == 404

    # Every variable used is defined, every icon is in the sprite, and nothing is styled inline.
    assert set(re.findall(r"var\((--[\w-]+)", style)) <= set(re.findall(r"(--[\w-]+):", style))
    sprite = visitor.get("/ui/icons.svg").text
    for template in ui._TEMPLATES.iterdir():
        source = template.read_text()
        assert " style=" not in source
        for name in re.findall(r'icon\("([\w-]+)"', source):
            assert f'id="{name}"' in sprite, name


def test_long_lists_and_sessions_go_on(admin, ann):
    """Paging keeps the filters."""
    other = "22222222-2222-4333-8444-555555555555"
    said = Transcript("long", session=other, minute=5)
    send(ann, [said.user(f"question {n}") for n in range(230)], session=other)
    first = admin.get("/prompts?q=question").text
    following = re.search(r'href="(\?[^"]*cursor=[^"]*)"', first)[1].replace("&amp;", "&")
    assert "q=question" in following
    assert "question 179" in admin.get("/prompts" + following).text

    key = reader.sessions(None, q="question")["items"][0]["key"]
    page = admin.get(f"/sessions/{key}").text
    following = re.search(r'href="(\?after=[^"]*)"', page)[1]
    assert "question 229" in admin.get(f"/sessions/{key}{following}").text


def test_moving_and_deleting(admin):
    """Both end where the session is, or no longer is."""
    store.add_identity("ben")
    form = {"key": form_key(admin)}
    moved = admin.post(f"/sessions/{only_session()}/move", data={**form, "identity": "ben"})
    assert "/people/ben" in moved.text
    admin.post(f"/sessions/{only_session()}/delete", data=form)
    assert reader.sessions(None)["items"] == []


def test_the_device_endpoint(visitor, ann):
    """Only a laptop's own token, and only a time or null."""
    laptop = store.pair(store.new_pairing_code("ann"), {"id": ann.device.client_id, "name": "l"})
    headers = {"Authorization": f"Bearer {laptop.token}"}
    moment = "2026-01-01T10:00:00Z"
    said = visitor.post("/v1/device", json={"paused_at": moment}, headers=headers)
    assert said.json() == {"paused_at": moment}
    for bad in ({}, [], {"paused_at": 5}, {"paused_at": "soon"}):
        assert visitor.post("/v1/device", json=bad, headers=headers).status_code == 400
    assert visitor.post("/v1/device", json={"paused_at": None}).status_code == 401
    assert reader.devices("ann")["items"][0]["paused_at"]


def test_a_hub_from_before_pausing_is_upgraded(ann, tmp_path):
    """The column is added and nothing is lost."""
    store.close_hub()
    database = sqlite3.connect(tmp_path / "hub" / "hub.db")
    database.execute("ALTER TABLE device DROP COLUMN paused_at")
    database.execute("PRAGMA user_version = 1")
    database.commit()
    database.close()
    store.open_hub(tmp_path / "hub")
    assert reader.devices("ann")["items"][0]["paused_at"] is None
    assert len(reader.sessions(None)["items"]) == 1


# --- the installer ---------------------------------------------------------------------


def test_fetching_the_installer_uses_nothing_up(visitor):
    """A link preview must not burn the code, nor the answer say whether one exists."""
    code = store.new_pairing_code("ann")
    assert visitor.get(f"/i/{code}").text.replace(code, "ABCD-EFGH") == (
        visitor.get("/i/ABCD-EFGH").text
    )
    store.pair(code, {"id": "bbbbbbbb-0000-4000-8000-000000000001"})
    for bad in ("x", "ABCD-EFGH;id", "$(id)"):
        assert visitor.get(f"/i/{bad}").status_code == 404


def fake_claude(folder, plugin_says):
    """A ``claude`` that installs a plugin whose launcher answers ``plugin_says``."""
    plugin = folder / "plugin"
    (plugin / "scripts").mkdir(parents=True)
    launcher = f'echo "$@" >"{folder}/setup"\necho "{plugin_says}"\n'
    (plugin / "scripts" / "launch.sh").write_text(launcher)
    listed = f'[{{"id": "promptkeep@promptkeep", "installPath": "{plugin}"}}]'
    script = (
        f"#!/bin/sh\necho \"$@\" >>'{folder}/calls'\n[ \"$2\" = list ] && echo '{listed}'\nexit 0\n"
    )
    (folder / "claude").write_text(script)
    (folder / "claude").chmod(0o755)


def run_installer(folder, text):
    """Pipe the script into sh, as the command does."""
    env = {"PATH": f"{folder}:/usr/bin:/bin", "HOME": str(folder)}
    return subprocess.run(["sh"], input=text, env=env, capture_output=True, text=True, timeout=30)


def test_the_installer_installs_and_pairs(tmp_path):
    """And counts as done only if the plugin said it is paired."""
    fake_claude(tmp_path, "Paired. Profile ann")
    done = run_installer(tmp_path, install.script(URL, "ABCD-EFGH", "some/where"))
    assert done.returncode == 0, done.stderr
    calls = (tmp_path / "calls").read_text()
    assert "marketplace add some/where" in calls
    assert calls.index("marketplace update promptkeep") < calls.index("plugin update promptkeep")
    assert (tmp_path / "setup").read_text().split() == ["setup", URL, "ABCD-EFGH"]


@pytest.mark.parametrize("has_claude", [True, False])
def test_the_installer_says_what_went_wrong(tmp_path, has_claude):
    """A used code, or no Claude Code at all."""
    if has_claude:
        fake_claude(tmp_path, "The hub did not accept that code.")
    done = run_installer(tmp_path, install.script(URL, "ABCD-EFGH", "some/where"))
    assert done.returncode == 1
    assert ("did not accept" if has_claude else "not found") in done.stderr


def test_a_download_cut_short_runs_nothing(tmp_path):
    """Everything is in a function that the last line calls."""
    fake_claude(tmp_path, "Paired.")
    text = install.script(URL, "ABCD-EFGH", "some/where")
    run_installer(tmp_path, text[: text.rindex("main")])
    assert not (tmp_path / "calls").exists()


def test_unencrypted_addresses_are_consented_to_by_the_hub():
    """The plugin refuses plain HTTP to another machine unless it is told."""
    assert '"$code" --allow-http' in install.script("http://10.0.0.5:8421", "ABCD-EFGH", "x")
    assert '"$code" --allow-http' not in install.script("http://localhost:1", "ABCD-EFGH", "x")
