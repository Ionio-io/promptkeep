"""Pausing: what is typed meanwhile never leaves the laptop, and the rest does."""

from __future__ import annotations

import json

import pytest

from .conftest import now


@pytest.fixture
def ann(laptop):
    """A laptop that records everything as Ann."""
    laptop.pair("ann")
    return laptop


def turn(session, prompt: str, reply: str) -> None:
    """One prompt with its answer."""
    session.prompt(prompt)
    session.write(reply)
    session.hook("Stop")


def pause(session) -> str:
    """Type /promptkeep:pause in a session."""
    session.prompt("/promptkeep:pause")
    said = session.laptop.cli("pause", "--session", session.id)
    session.hook("Stop")
    return said


def resume(session) -> str:
    """Type /promptkeep:resume in a session."""
    session.prompt("/promptkeep:resume")
    said = session.laptop.cli("resume", "--session", session.id)
    session.hook("Stop")
    return said


def heard(session) -> str:
    """Everything the hub has of a session, after sending all there is."""
    session.laptop.idle()
    session.laptop.cli("sync")
    return " ".join(text for _, _, text in session.laptop.hub.stored("ann", session.id))


def test_a_pause_in_the_middle_of_a_session(ann):
    """Before and after are recorded in the same session, and what is between never is."""
    session = ann.session()
    session.start()
    turn(session, "before", "answer one")
    assert "paused" in pause(session)
    turn(session, "secret", "secret answer")
    assert "/clear" in resume(session)
    turn(session, "after", "answer two")

    got = heard(session)
    assert all(word in got for word in ("before", "answer one", "after", "answer two"))
    assert "secret" not in got


def test_what_was_typed_while_paused_cannot_be_sent_later(ann):
    """Neither sending everything again nor importing brings it back."""
    session = ann.session()
    session.start()
    turn(session, "before", "one")
    pause(session)
    turn(session, "secret", "secret answer")
    resume(session)
    session.write("a late secret", timestamp="2020-01-01T00:00:00.000Z")
    turn(session, "after", "two")
    heard(session)

    ann.cli("sync", "--again")
    ann.cli("import", "--profile", "ann", "--all", "--yes")
    ann.cli("import", "--profile", "ann", "--only", session.id, "--yes")
    assert "secret" not in heard(session)


def test_records_that_repeat_paused_content_stay_home(ann):
    """Titles carry no time, and compacting sums up everything so far."""
    session = ann.session()
    session.start()
    turn(session, "before", "one")
    pause(session)
    turn(session, "secret", "secret answer")
    resume(session)
    session.write("the secret summary", isCompactSummary=True)
    with open(session.path, "a") as file:
        file.write(json.dumps({"type": "last-prompt", "lastPrompt": "secret"}) + "\n")
    turn(session, "after", "two")

    got = heard(session)
    assert "after" in got and "secret" not in got


def test_other_open_sessions_pause_too_and_go_on_unharmed(ann):
    """One nobody touched meanwhile loses nothing, titles included."""
    here, there = ann.session(), ann.session()
    for session in (here, there):
        session.start()
        turn(session, "before", "one")
    pause(here)
    there.write("a line from the background")
    resume(here)
    with open(there.path, "a") as file:
        file.write(json.dumps({"type": "custom-title", "message": "a title"}) + "\n")
    turn(there, "after", "two")

    got = heard(there)
    assert "after" in got and "a title" in got
    assert "background" not in got


def test_an_answer_still_under_way_when_recording_resumes(ann):
    """Another session goes on being withheld until Claude has answered what was typed there."""
    here, there = ann.session(), ann.session()
    for session in (here, there):
        session.start()
        turn(session, "before", "one")
    pause(here)
    there.prompt("secret")
    resume(here)
    there.write("secret answer", timestamp=now())
    there.hook("Stop")
    turn(there, "after", "two")

    got = heard(there)
    assert "after" in got and "secret" not in got


def test_sessions_started_while_paused(ann):
    """The start says so; the session is recorded from the resume on."""
    first = ann.session()
    first.start()
    pause(first)
    session = ann.session()
    assert "paused" in session.start()
    turn(session, "secret", "secret answer")
    resume(session)
    turn(session, "after", "two")
    assert "paused" not in ann.session().start()

    got = heard(session)
    assert "after" in got and "secret" not in got


def test_a_session_open_but_still_empty_when_the_pause_began(ann):
    """Its first prompt is on disk before the hook that reports it, and is not sent."""
    waiting, other = ann.session(), ann.session()
    waiting.start()
    pause(other)
    turn(waiting, "secret", "secret answer")
    resume(other)
    turn(waiting, "after", "two")

    got = heard(waiting)
    assert "after" in got and "secret" not in got


def test_a_session_first_met_by_a_prompt_while_paused(ann):
    """Its record is there before its hook, and must not count as merely unclaimed."""
    pause(ann.session())
    session = ann.session()
    turn(session, "secret", "secret answer")
    resume(session)
    ann.cli("import", "--profile", "ann", "--all", "--yes")
    assert "secret" not in heard(session)


def test_files_and_sub_agents_of_a_pause(ann):
    """Neither a tool's result nor a helper's transcript from the pause is sent."""
    session = ann.session()
    session.start()
    turn(session, "before", "one")
    pause(session)
    session.write("secret task", to="subagents/agent-1.jsonl")
    (session.folder / "tool-results").mkdir(parents=True)
    (session.folder / "tool-results" / "a.txt").write_text("secret result")
    turn(session, "secret", "secret answer")
    resume(session)
    session.write("secret, still at it", to="subagents/agent-1.jsonl")
    turn(session, "after", "two")
    heard(session)

    assert ann.hub.stored("ann", session.id, "subagents/agent-1.jsonl") == []
    assert ann.hub.files == {}


def test_a_fork_of_a_session_with_a_pause_in_it_is_private(ann):
    """It begins with a copy of everything, the paused part included."""
    session = ann.session()
    session.start()
    turn(session, "before", "one")
    pause(session)
    turn(session, "secret", "secret answer")
    resume(session)

    fork = ann.session()
    fork.path.write_text(session.path.read_text().replace(session.id, fork.id))
    fork.start("fork")
    turn(fork, "after", "two")
    assert heard(fork) == ""


def test_use_while_paused(ann):
    """Only `off` can be said during a pause, and it outlasts it."""
    session = ann.session()
    session.start()
    pause(session)
    assert "resume" in session.use("ann", ok=False)
    session.use("off")
    resume(session)
    turn(session, "secret", "two")
    assert "secret" not in heard(session)


def test_pausing_twice_and_resuming_twice(ann):
    """Repeating either is harmless and says so."""
    session = ann.session()
    session.start()
    pause(session)
    assert "already" in pause(session)
    assert "PAUSED" in ann.cli("status")
    resume(session)
    assert "not paused" in resume(session)
    turn(session, "after", "two")
    assert "after" in heard(session)


def test_an_unpaired_machine_has_nothing_to_pause(laptop):
    """It says so rather than pretending."""
    assert "not paired" in laptop.cli("pause", ok=False)


def test_the_hub_learns_of_a_pause_and_of_its_end(ann):
    """Also when it was offline at the time."""
    session = ann.session()
    session.start()
    ann.idle()
    ann.hub.stop()
    pause(session)
    ann.idle()
    ann.hub.start()
    ann.cli("sync")
    assert ann.hub.paused["ann"] == ann.config()["paused"]

    resume(session)
    ann.idle()
    assert ann.hub.paused["ann"] is None
