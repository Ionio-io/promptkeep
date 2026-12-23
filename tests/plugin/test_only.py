"""Limiting recording to chosen folders: what is typed anywhere else never leaves the laptop."""

from __future__ import annotations

import pytest

from .test_pause import heard, pause, resume, turn


@pytest.fixture
def ann(laptop):
    """A laptop that records everything as Ann, with a second project beside ``work``."""
    laptop.pair("ann")
    laptop.other = laptop.root / "other"
    laptop.other.mkdir()
    return laptop


def only(session, *args, ok: bool = True) -> str:
    """Type /promptkeep:only in a session."""
    session.prompt("/promptkeep:only")
    said = session.laptop.cli("only", "--session", session.id, *args, ok=ok, cwd=session.cwd)
    session.hook("Stop")
    return said


def test_only_this_folder_and_what_is_below_it(ann):
    """The folder it was typed in goes on, unbroken; new sessions elsewhere are not recorded."""
    here = ann.session()
    here.start()
    turn(here, "before", "one")
    assert str(ann.work) in only(here)
    turn(here, "after", "two")

    below = ann.work / "deep" / "down"
    below.mkdir(parents=True)
    inside, elsewhere = ann.session(below), ann.session(ann.other)
    assert "as ann" in inside.start()
    assert "/promptkeep:only" in elsewhere.start()
    turn(inside, "inside", "three")
    turn(elsewhere, "secret", "secret answer")

    assert "before" in heard(here) and "after" in heard(here)
    assert "inside" in heard(inside)
    assert heard(elsewhere) == ""


def test_a_session_already_open_elsewhere_stops(ann):
    """What it held is still sent; what follows is not, sub-agents and files included."""
    here, there = ann.session(), ann.session(ann.other)
    for session in (here, there):
        session.start()
        turn(session, "before", "one")
    only(here)
    there.write("secret task", to="subagents/agent-1.jsonl")
    (there.folder / "tool-results").mkdir(parents=True)
    (there.folder / "tool-results" / "a.txt").write_text("secret result")
    turn(there, "secret", "secret answer")
    there.start("resume")
    turn(there, "secret again", "secret answer")

    got = heard(there)
    assert "before" in got and "secret" not in got
    assert ann.hub.stored("ann", there.id, "subagents/agent-1.jsonl") == []
    assert ann.hub.files == {}


def test_lifting_the_limit_does_not_send_what_it_kept_back(ann):
    """Neither by itself, nor by sending again, nor by importing."""
    here, there = ann.session(), ann.session(ann.other)
    here.start()
    only(here)
    there.start()
    turn(there, "secret", "secret answer")
    assert "Every folder is recorded again" in only(here, "clear")
    turn(there, "after", "two")

    ann.cli("sync", "--again")
    ann.cli("import", "--profile", "ann", "--all", "--yes")
    got = heard(there)
    assert "after" in got and "secret" not in got


def test_adding_the_folder_of_a_session_under_way(ann):
    """It is recorded from there on, the first folder still is, and Claude's memory is mentioned."""
    here, there = ann.session(), ann.session(ann.other)
    here.start()
    only(here)
    there.start()
    turn(there, "secret", "secret answer")
    said = only(there)
    assert str(ann.work) in said and str(ann.other) in said and "/clear" in said
    turn(there, "after", "two")
    turn(here, "still", "three")

    assert "after" in heard(there) and "secret" not in heard(there)
    assert "still" in heard(here)


def test_naming_another_folder_leaves_this_session_out(ann):
    """It says so at once, and refuses a folder that is not there without changing anything."""
    here = ann.session()
    here.start()
    assert "no folder" in only(here, str(ann.root / "missing"), ok=False)
    assert ann.config()["only"] == []
    assert "not recorded from here on" in only(here, str(ann.other))
    turn(here, "secret", "secret answer")
    assert "secret" not in heard(here)


def test_a_folder_is_listed_once(ann):
    """Neither the same one twice nor one below it is added."""
    here = ann.session()
    here.start()
    (ann.work / "deep").mkdir()
    only(here)
    only(here)
    only(here, str(ann.work / "deep"))
    assert len(ann.config()["only"]) == 1


def test_a_pause_and_a_limit_together(ann):
    """Resuming lifts the pause alone, and lifting the limit does not end a pause."""
    here, there = ann.session(), ann.session(ann.other)
    for session in (here, there):
        session.start()
    only(here)
    pause(here)
    turn(here, "secret", "secret answer")
    assert "still not recorded" in resume(there)
    turn(there, "secret", "secret answer")
    turn(here, "after", "two")
    pause(here)
    assert "still paused" in only(here, "clear")
    turn(there, "secret", "secret answer")

    assert "after" in heard(here) and "secret" not in heard(here)
    assert "secret" not in heard(there)


def test_no_profile_or_import_gets_around_the_limit(ann):
    """A rule, a choice and an import for a folder outside it change nothing, and say so."""
    old = ann.session(ann.other)
    old.write("secret from before", cwd=str(ann.other))
    here, there = ann.session(), ann.session(ann.other)
    here.start()
    only(here)
    there.start()
    assert "/promptkeep:only" in there.use("ann", ok=False)
    assert str(ann.work) in ann.cli("use", "ann", "--here", ann.other)
    said = ann.cli("import", "--profile", "ann", "--all", "--yes")
    assert "Left out: 1 sessions outside" in said
    turn(there, "secret", "secret answer")
    assert heard(there) == heard(old) == ""


def test_a_folder_that_is_off_stays_off(ann):
    """The limit adds no recording of its own, and does not pretend to."""
    ann.cli("use", "off", "--here", ann.work)
    here = ann.session()
    here.start()
    assert "not recorded" in only(here)
    turn(here, "secret", "secret answer")
    assert heard(here) == ""


def test_status_names_the_folders(ann):
    """Also what a new session in a folder outside them would be."""
    here = ann.session()
    here.start()
    only(here)
    assert str(ann.work) in ann.cli("status")
    assert "would be not recorded" in ann.cli("status", cwd=ann.other)


def test_an_unpaired_machine_has_nothing_to_limit(laptop):
    """It says so rather than pretending."""
    assert "not paired" in laptop.cli("only", ok=False)
