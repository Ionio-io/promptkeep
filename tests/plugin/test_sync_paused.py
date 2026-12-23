"""Sending a chat that was typed while paused: when its owner asks for it there, and only then."""

from __future__ import annotations

import json

import pytest

from .test_only import only
from .test_pause import heard, pause, resume, turn


@pytest.fixture
def ann(laptop):
    """A laptop that records everything as Ann, with a second project beside ``work``."""
    laptop.pair("ann")
    laptop.other = laptop.root / "other"
    laptop.other.mkdir()
    return laptop


def sync(session, *args, ok: bool = True) -> str:
    """Type /promptkeep:sync in a session."""
    session.prompt("/promptkeep:sync")
    said = session.laptop.cli("sync", "--session", session.id, *args, ok=ok)
    session.hook("Stop")
    return said


def paused_chat(ann):
    """A chat with a word before the pause and one during it."""
    session = ann.session()
    session.start()
    turn(session, "before", "one")
    pause(session)
    turn(session, "meanwhile", "two")
    return session


def test_sync_sends_a_paused_chat_and_stays_paused(ann):
    """All there is so far, helpers and files too; what follows waits for the next sync."""
    session = paused_chat(ann)
    session.write("a helper", to="subagents/agent-1.jsonl")
    (session.folder / "tool-results").mkdir()
    (session.folder / "tool-results" / "a.txt").write_text("a result")
    assert "meanwhile" not in heard(session)

    said = sync(session)
    assert "while paused" in said and "still paused" in said
    assert "meanwhile" in heard(session)
    assert ann.hub.says("ann", session.id, "subagents/agent-1.jsonl") == ["a helper"]
    assert [file["body"] for file in ann.hub.files.values()] == [b"a result"]

    turn(session, "secret", "three")
    assert "secret" not in heard(session)
    sync(session)
    assert "secret" in heard(session)


@pytest.mark.parametrize("source", ["startup", "clear"])
def test_a_chat_begun_while_paused(ann, source):
    """Work paused from the first word, sync once done."""
    pause(ann.session())
    session = ann.session()
    session.start(source)
    turn(session, "meanwhile", "one")
    assert heard(session) == ""
    sync(session)
    assert "meanwhile" in heard(session)


def test_other_paused_chats_stay_private(ann):
    """Not by a sync in another chat, and not by one in a terminal."""
    session, private = paused_chat(ann), ann.session()
    private.start()
    turn(private, "secret", "one")
    sync(session)
    assert "type /promptkeep:sync in it" in ann.cli("sync")
    assert heard(private) == ""


def test_after_resuming_it_has_to_be_asked_for(ann):
    """An ordinary sync only says that a part was left out, and how to send it."""
    session = paused_chat(ann)
    assert "--paused" in resume(session)
    turn(session, "after", "three")
    with open(session.path, "a") as file:
        file.write(json.dumps({"type": "custom-title", "message": "a title"}) + "\n")
    assert "--paused" in sync(session)
    got = heard(session)
    assert "after" in got and "meanwhile" not in got and "a title" not in got

    # With nothing left to hide, what might have quoted it goes too.
    assert "--paused" not in sync(session, "--paused")
    got = heard(session)
    assert "meanwhile" in got and "a title" in got
    turn(session, "and on", "four")
    assert "and on" in heard(session)


def test_two_pauses_in_one_chat(ann):
    """One sync covers both, and leaves nothing out."""
    session = paused_chat(ann)
    resume(session)
    turn(session, "between", "three")
    pause(session)
    turn(session, "again", "four")
    sync(session)
    resume(session)
    turn(session, "after", "five")
    got = heard(session)
    assert all(word in got for word in ("before", "meanwhile", "between", "again", "after"))


def test_a_chat_that_is_off_stays_off(ann):
    """Off is for good, whatever is typed afterwards."""
    session = paused_chat(ann)
    session.use("off")
    assert "stays on this machine" in sync(session)
    resume(session)
    sync(session, "--paused")
    assert "meanwhile" not in heard(session)


def test_a_folder_that_is_left_out_is_never_sent(ann):
    """Neither while it is left out nor once it no longer is, paused as well or not."""
    here, there = ann.session(), ann.session(ann.other)
    here.start()
    there.start()
    only(here)
    turn(there, "secret one", "one")
    assert "only chosen folders" in sync(there)
    pause(here)
    turn(there, "secret two", "two")
    sync(there)

    # Left out no more, but still paused: only from here on is it an ordinary pause.
    only(here, "clear")
    turn(there, "meanwhile", "three")
    sync(there)
    resume(there)
    sync(there, "--paused")
    got = heard(there)
    assert "meanwhile" in got and "secret" not in got


def test_what_an_older_version_paused_keeps_its_promise(ann):
    """It said never, so what it left behind is not on offer."""
    session = paused_chat(ann)
    ann.idle()
    path = ann.home / "sessions" / f"{session.id}.json"
    old = json.loads(path.read_text())
    for file in old["files"].values():
        for segment in file["segments"]:
            segment.pop("paused", None)
    path.write_text(json.dumps(old))
    assert "nothing typed while paused that could be sent" in sync(session)
    assert "meanwhile" not in heard(session)


def test_a_chat_from_before_pairing_says_what_is_missing(laptop):
    """Sync names the part it leaves out, with a command that sends it."""
    session = laptop.session()
    turn(session, "long ago", "one")
    laptop.pair("ann")
    turn(session, "today", "two")
    said = sync(session)
    assert f"import --profile ann --only {session.id} --yes" in said
    assert "long ago" not in heard(session)
    laptop.cli("import", "--profile", "ann", "--only", session.id, "--yes")
    assert "long ago" in heard(session)


def test_a_sync_with_nothing_to_do_says_so(ann):
    """Rather than counting to zero."""
    session = ann.session()
    session.start()
    turn(session, "before", "one")
    heard(session)
    assert "Nothing more" in ann.cli("sync")
    assert "in the chat you want" in ann.cli("sync", "--paused", ok=False)
