"""Pausing a single chat, and the plugin keeping itself up to date."""

from __future__ import annotations

import json

import pytest

from .test_only import only
from .test_pause import heard, pause, resume, turn
from .test_sync_paused import sync


@pytest.fixture
def ann(laptop):
    """A laptop that records everything as Ann, with a second project beside ``work``."""
    laptop.pair("ann")
    laptop.other = laptop.root / "other"
    laptop.other.mkdir()
    return laptop


def pause_chat(session) -> str:
    """Type /promptkeep:pause chat in a session."""
    session.prompt("/promptkeep:pause chat")
    said = session.laptop.cli("pause", "--session", session.id, "chat")
    session.hook("Stop")
    return said


def two_chats(ann):
    """Two open chats with a word in each; the first one is then paused."""
    here, there = ann.session(), ann.session()
    for session in (here, there):
        session.start()
        turn(session, "before", "one")
    assert "This chat is paused" in pause_chat(here)
    return here, there


def test_only_this_chat_is_paused(ann):
    """Another open chat and a new one go on; this one does again after its own resume."""
    here, there = two_chats(ann)
    turn(here, "secret", "secret answer")
    turn(there, "elsewhere", "two")
    new = ann.session()
    assert "as ann" in new.start("clear")
    assert "already" in pause_chat(here)
    assert "chat is paused" in ann.cli("status", "--session", here.id)
    assert ann.hub.paused.get("ann") is None

    assert "elsewhere" in heard(there) and "secret" not in heard(here)
    resume(here)
    turn(here, "after", "three")
    assert "after" in heard(here) and "secret" not in heard(here)


def test_it_stays_paused_when_it_is_continued_later(ann):
    """In a new Claude too, which says so at the start."""
    here, _ = two_chats(ann)
    assert "this chat is paused" in here.start("resume")
    turn(here, "secret", "secret answer")
    assert "secret" not in heard(here)


def test_resuming_elsewhere_does_not_end_it(ann):
    """The machine's pause ends for the others alone; resuming here ends both."""
    here, there = two_chats(ann)
    pause(there)
    resume(there)
    turn(here, "secret", "secret answer")
    turn(there, "elsewhere", "two")
    assert "secret" not in heard(here) and "elsewhere" in heard(there)

    pause(there)
    resume(here)
    turn(here, "after", "three")
    turn(there, "and there", "four")
    assert "after" in heard(here) and "and there" in heard(there)


def test_resuming_the_chat_alone_leaves_the_machine_paused(ann):
    """And says that this chat is therefore still not recorded."""
    here, there = two_chats(ann)
    pause(there)
    said = ann.cli("resume", "--session", here.id, "chat")
    assert "still not recorded" in said and ann.config()["paused"]


def test_sync_sends_a_chat_paused_by_itself(ann):
    """Through a pause of the machine in the middle as well, and it stays paused."""
    here, there = two_chats(ann)
    turn(here, "meanwhile", "two")
    pause(there)
    turn(here, "twice over", "three")
    resume(there)
    sync(here)
    turn(here, "secret", "secret answer")
    got = heard(here)
    assert "meanwhile" in got and "twice over" in got and "secret" not in got


def test_a_chat_paused_before_its_first_word(ann):
    """Nothing of it is sent, whether or not its start was seen."""
    started, unseen = ann.session(), ann.session()
    started.start()
    for session in (started, unseen):
        ann.cli("pause", "--session", session.id, "chat")
        turn(session, "secret", "secret answer")
        assert heard(session) == ""


def test_a_paused_chat_in_a_folder_left_out(ann):
    """What is left out is never sent, and resuming the chat does not bring the folder back."""
    here, there = ann.session(), ann.session(ann.other)
    here.start()
    there.start()
    pause_chat(there)
    only(here)
    turn(there, "secret", "secret answer")
    sync(there)
    assert "still not recorded" in resume(there)
    assert "secret" not in heard(there)


def test_a_terminal_has_no_chat_to_pause(ann):
    """It says where to type it, and pauses nothing."""
    assert "in the chat you mean" in ann.cli("pause", "chat", ok=False)
    assert ann.config()["paused"] is None


# --- updates --------------------------------------------------------------------------

SOURCE = {"source": "github", "repo": "someone/promptkeep"}


def pair_with(laptop, settings: str) -> str:
    """Pair with these settings in place, and return what they became."""
    laptop.claude.mkdir(exist_ok=True)
    path = laptop.claude / "settings.json"
    path.write_text(settings)
    path.chmod(0o640)
    laptop.pair("ann")
    assert path.stat().st_mode & 0o777 == 0o640
    return path.read_text()


def test_pairing_switches_on_auto_update_and_touches_nothing_else(laptop):
    """Every other setting and marketplace stays as it was."""
    before = {"model": "ü", "extraKnownMarketplaces": {"a": {"source": SOURCE}}}
    before["extraKnownMarketplaces"]["promptkeep"] = {"source": SOURCE}
    after = json.loads(pair_with(laptop, json.dumps(before)))
    before["extraKnownMarketplaces"]["promptkeep"]["autoUpdate"] = True
    assert after == before


@pytest.mark.parametrize(
    "settings",
    [
        json.dumps({"extraKnownMarketplaces": {"promptkeep": {"autoUpdate": False}}}),
        json.dumps({"model": "x"}),
        "{ not json",
    ],
)
def test_auto_update_is_left_alone(laptop, settings):
    """Somebody's own choice, an unknown source and a broken file; pairing works all the same."""
    assert pair_with(laptop, settings) == settings
