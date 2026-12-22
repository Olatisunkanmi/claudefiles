"""Tests for bin/pm-ledger (append-only PM ledger writer and folder)."""

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent / "bin" / "pm-ledger"


def run(home, *args):
    env = {"CLAUDE_HOME": str(home), "PATH": "/usr/bin:/bin"}
    return subprocess.run(
        [sys.executable, str(BIN), *args], capture_output=True, text=True, env=env
    )


def ledger(home, project="p"):
    return Path(home) / "pm" / project / "ledger.jsonl"


def lines(home, project="p"):
    return ledger(home, project).read_text().splitlines()


def test_append_writes_one_json_line(tmp_path):
    r = run(tmp_path, "append", "--project", "p", "--event", "claimed", "--ticket", "ABC-1")
    assert r.returncode == 0
    (line,) = lines(tmp_path)
    obj = json.loads(line)
    assert obj["event"] == "claimed" and obj["ticket"] == "ABC-1"
    assert obj["ts"].endswith("Z")
    assert r.stdout.strip() == line


def test_unknown_event_rejected(tmp_path):
    r = run(tmp_path, "append", "--project", "p", "--event", "bogus", "--ticket", "A-1")
    assert r.returncode == 2
    assert not ledger(tmp_path).exists()


def test_checked_in_has_no_ticket_and_set_bools(tmp_path):
    r = run(tmp_path, "append", "--project", "p", "--event", "checked_in",
            "--set", "scan_complete=true", "--set", "sha=true1", "--set", "n=5")
    obj = json.loads(r.stdout)
    assert "ticket" not in obj
    assert obj["scan_complete"] is True
    assert obj["sha"] == "true1" and obj["n"] == "5"


def test_reason_file_stored_verbatim_single_line(tmp_path):
    nasty = "it's \"q\" $(rm -rf /) `id`\nline two\\n \u00e9\n\n"
    f = tmp_path / "r.md"
    f.write_text(nasty)
    r = run(tmp_path, "append", "--project", "p", "--event", "blocked",
            "--ticket", "A-1", "--reason-file", str(f))
    assert r.returncode == 0
    (line,) = lines(tmp_path)
    assert json.loads(line)["reason"] == "it's \"q\" $(rm -rf /) `id` line two\\n \u00e9"


def test_two_appends_two_valid_lines(tmp_path):
    cmd = [sys.executable, str(BIN), "append", "--project", "p", "--event", "claimed", "--ticket"]
    env = {"CLAUDE_HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    procs = [subprocess.Popen(cmd + [k], env=env, stdout=subprocess.DEVNULL) for k in ("A-1", "A-2")]
    assert [p.wait() for p in procs] == [0, 0]
    assert {json.loads(x)["ticket"] for x in lines(tmp_path)} == {"A-1", "A-2"}


def seed(home, rows):
    p = ledger(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows) + "\n")


def fold(home, *extra):
    r = run(home, "fold", "--project", "p", *extra)
    assert r.returncode == 0
    return json.loads(r.stdout)


def test_fold_missing_ledger_is_empty(tmp_path):
    out = fold(tmp_path)
    assert out["tickets"] == {} and out["unparsable_lines"] == 0 and out["cutoff"]


def test_fold_per_ticket_fields(tmp_path):
    seed(tmp_path, [
        {"ts": "2026-01-01T00:00:00Z", "event": "dispatched", "ticket": "A-1", "reason": "backend"},
        {"ts": "2026-01-01T01:00:00Z", "event": "worktree_created", "ticket": "A-1", "worktree": "/w1", "branch": "b1"},
        {"ts": "2026-01-01T02:00:00Z", "event": "pr_linked", "ticket": "A-1", "pr": "u1"},
        {"ts": "2026-01-01T03:00:00Z", "event": "verified", "ticket": "A-1", "sha": "s1", "pr": "u2"},
        {"ts": "2026-01-01T04:00:00Z", "event": "dispatched", "ticket": "A-1", "reason": "frontend"},
        {"ts": "2026-01-01T05:00:00Z", "event": "verified", "ticket": "A-1", "sha": "s2"},
    ])
    t = fold(tmp_path)["tickets"]["A-1"]
    assert (t["first_ts"], t["last_ts"]) == ("2026-01-01T00:00:00Z", "2026-01-01T05:00:00Z")
    assert (t["branch"], t["worktree"], t["pr"]) == ("b1", "/w1", "u2")
    assert (t["agent"], t["verified_sha"], t["worktree_open"]) == ("frontend", "s2", True)


def test_worktree_removed_closes(tmp_path):
    seed(tmp_path, [
        {"ts": "2026-01-01T00:00:00Z", "event": "worktree_created", "ticket": "A-1"},
        {"ts": "2026-01-01T01:00:00Z", "event": "worktree_removed", "ticket": "A-1"},
    ])
    assert fold(tmp_path)["tickets"]["A-1"]["worktree_open"] is False


def test_sent_back_count_resets_on_verified_or_status_set(tmp_path):
    ev = lambda e, i: {"ts": "2026-01-01T0%d:00:00Z" % i, "event": e, "ticket": "A-1"}
    seed(tmp_path, [ev("sent_back", 1), ev("verified", 2), ev("sent_back", 3), ev("sent_back", 4)])
    assert fold(tmp_path)["tickets"]["A-1"]["sent_back_count"] == 2
    seed_more = ledger(tmp_path)
    seed_more.write_text(seed_more.read_text() + json.dumps(ev("status_set", 5)) + "\n"
                         + json.dumps(ev("sent_back", 6)) + "\n")
    assert fold(tmp_path)["tickets"]["A-1"]["sent_back_count"] == 1


def test_unparsable_lines_counted_not_fatal(tmp_path):
    seed(tmp_path, ["{not json", "[1,2]", {"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-1"}])
    out = fold(tmp_path)
    assert out["unparsable_lines"] == 2 and "A-1" in out["tickets"]


def test_ticket_filter(tmp_path):
    seed(tmp_path, [
        {"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-1"},
        {"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-2"},
    ])
    assert list(fold(tmp_path, "--ticket", "A-2")["tickets"]) == ["A-2"]


def test_cutoff_ignores_incomplete_scans(tmp_path):
    seed(tmp_path, [
        {"ts": "2026-01-01T00:00:00Z", "event": "checked_in", "scan_complete": True},
        {"ts": "2026-01-02T00:00:00Z", "event": "checked_in", "scan_complete": False},
        {"ts": "2026-01-03T00:00:00Z", "event": "checked_in", "scan_complete": "false"},
    ])
    out = fold(tmp_path)
    assert out["cutoff"] == "2026-01-01T00:00:00Z" and out["tickets"] == {}


def test_cutoff_default_is_14_days_back(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-02T00:00:00Z", "event": "checked_in", "scan_complete": False}])
    got = datetime.strptime(fold(tmp_path)["cutoff"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert abs((datetime.now(timezone.utc) - timedelta(days=14) - got).total_seconds()) < 120



def test_append_rejects_reserved_set_fields(tmp_path):
    for field in ("ts", "event", "ticket", "reason"):
        r = run(tmp_path, "append", "--project", "p", "--event", "verified",
                "--ticket", "ABC-1", "--set", field + "=x")
        assert r.returncode == 2, field
    assert not ledger(tmp_path).exists()


def append(home, *args, project="p"):
    return run(home, "append", "--project", project, *args)


def events(home, *extra):
    r = run(home, "events", "--project", "p", *extra)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout), r.stderr


EV = [
    {"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-1", "x": "y"},
    {"ts": "2026-01-01T01:00:00Z", "event": "verified", "ticket": "A-2"},
    {"ts": "2026-01-01T02:00:00Z", "event": "status_set", "ticket": "A-1"},
]


def test_events_all_ticket_since_and_unparsable(tmp_path):
    seed(tmp_path, [EV[0], "{bad", EV[1], EV[2]])
    out, err = events(tmp_path)
    assert [e["ts"] for e in out] == [e["ts"] for e in EV] and out[0]["x"] == "y"
    assert "1" in err
    assert [e["event"] for e in events(tmp_path, "--ticket", "A-1")[0]] == ["claimed", "status_set"]
    assert [e["ticket"] for e in events(tmp_path, "--since", "2026-01-01T01:00:00Z")[0]] == ["A-2", "A-1"]


def test_events_missing_ledger_is_empty_array(tmp_path):
    assert events(tmp_path)[0] == []


def test_events_bad_since_rejected(tmp_path):
    assert run(tmp_path, "events", "--project", "p", "--since", "yesterday").returncode == 2


def correlate(home, changes):
    f = Path(home) / "changes.json"
    f.write_text(json.dumps(changes))
    r = run(home, "correlate", "--project", "p", "--changes-file", str(f))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_correlate_reports_changes_without_event_within_600s(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-01T00:00:00Z", "event": "status_set", "ticket": "A-1"}])
    ok1 = {"ticket": "A-1", "ts": "2026-01-01T00:10:00Z", "to": "done"}
    ok2 = {"ticket": "A-1", "ts": "2025-12-31T23:50:00Z", "to": "done"}
    late = {"ticket": "A-1", "ts": "2026-01-01T00:10:01Z", "to": "done"}
    other = {"ticket": "A-2", "ts": "2026-01-01T00:00:00Z", "to": "done"}
    assert correlate(tmp_path, [ok1, ok2, late, other])["violations"] == [late, other]


def test_correlate_pr_linked_does_not_cover_move_to_in_review(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-01T00:00:00Z", "event": "pr_linked", "ticket": "A-1"}])
    c = {"ticket": "A-1", "ts": "2026-01-01T00:00:30Z", "to": "in_review"}
    assert correlate(tmp_path, [c])["violations"] == [c]


def test_correlate_matches_event_by_target_status(tmp_path):
    seed(tmp_path, [
        {"ts": "2026-01-01T00:00:00Z", "event": "verified", "ticket": "A-1"},
        {"ts": "2026-01-01T00:00:00Z", "event": "blocked", "ticket": "A-2"},
        {"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-3"},
        {"ts": "2026-01-01T00:00:00Z", "event": "planned", "ticket": "A-4"},
        {"ts": "2026-01-01T00:00:00Z", "event": "done_confirmed", "ticket": "A-5"},
    ])
    ts = "2026-01-01T00:01:00Z"
    good = [{"ticket": "A-1", "ts": ts, "to": "in_review"}, {"ticket": "A-2", "ts": ts, "to": "blocked"},
            {"ticket": "A-3", "ts": ts, "to": "in_progress"}, {"ticket": "A-4", "ts": ts, "to": "todo"},
            {"ticket": "A-5", "ts": ts, "to": "done"}]
    bad = [{"ticket": "A-1", "ts": ts, "to": "done"}, {"ticket": "A-3", "ts": ts, "to": "done"}]
    assert correlate(tmp_path, good + bad)["violations"] == bad


def test_correlate_requires_to(tmp_path):
    f = tmp_path / "c.json"
    f.write_text(json.dumps([{"ticket": "A-1", "ts": "2026-01-01T00:00:00Z"}]))
    assert run(tmp_path, "correlate", "--project", "p", "--changes-file", str(f)).returncode == 2


def test_correlate_accepts_fractions_and_offsets(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-01T00:00:00.123Z", "event": "claimed", "ticket": "A-1"}])
    c = {"ticket": "A-1", "ts": "2026-01-01T01:00:30+01:00", "to": "in_progress"}
    assert correlate(tmp_path, [c])["violations"] == []


def test_correlate_unparsable_ts_reported_separately(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-1"}])
    good = {"ticket": "A-1", "ts": "2026-01-01T00:00:00Z", "to": "in_progress"}
    bad = {"ticket": "A-1", "ts": "yesterday", "to": "in_progress"}
    out = correlate(tmp_path, [good, bad])
    assert out == {"violations": [], "unparsable": [bad]}


def test_since_and_scan_started_accept_offsets(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-01T00:00:00Z", "event": "claimed", "ticket": "A-1"}])
    r = run(tmp_path, "events", "--project", "p", "--since", "2026-01-01T00:59:59.5+01:00")
    assert r.returncode == 0 and len(json.loads(r.stdout)) == 1
    r = append(tmp_path, "--event", "checked_in", "--set", "scan_started=2026-01-01T09:00:00.250+02:00")
    assert r.returncode == 0, r.stderr


def test_help_mentions_worker_owner_and_unparsable(tmp_path):
    out = run(tmp_path, "append", "--help").stdout.replace("\n", " ")
    assert "actor=worker:owner (or owner) on claimed" in " ".join(out.split())
    assert "unparsable" in " ".join(run(tmp_path, "correlate", "--help").stdout.split())


def test_correlate_missing_ledger_flags_all(tmp_path):
    c = {"ticket": "A-1", "ts": "2026-01-01T00:00:00Z", "to": "done"}
    assert correlate(tmp_path, [c])["violations"] == [c]


def test_correlate_malformed_changes_file(tmp_path):
    f = tmp_path / "c.json"
    f.write_text("{}")
    assert run(tmp_path, "correlate", "--project", "p", "--changes-file", str(f)).returncode == 2


def wt(i, event, path, **kw):
    return dict({"ts": "2026-01-01T0%d:00:00Z" % i, "event": event, "ticket": "A-1", "worktree": path}, **kw)


def test_verify_worktree_does_not_touch_owner_worktree(tmp_path):
    seed(tmp_path, [
        wt(1, "worktree_created", "/own", branch="b"),
        wt(2, "worktree_created", "/ver", kind="verify", branch="vb"),
        wt(3, "worktree_removed", "/ver", kind="verify"),
    ])
    t = fold(tmp_path)["tickets"]["A-1"]
    assert t["worktrees"] == [
        {"path": "/own", "kind": "owner", "open": True},
        {"path": "/ver", "kind": "verify", "open": False},
    ]
    assert (t["worktree"], t["worktree_open"], t["branch"]) == ("/own", True, "b")


def test_owner_removed_by_path_and_verify_open_ignored(tmp_path):
    seed(tmp_path, [
        wt(1, "worktree_created", "/own"),
        wt(2, "worktree_created", "/ver", kind="verify"),
        wt(3, "worktree_removed", "/own"),
    ])
    t = fold(tmp_path)["tickets"]["A-1"]
    assert t["worktree_open"] is False
    assert [w["open"] for w in t["worktrees"]] == [False, True]


def test_append_kind_validated(tmp_path):
    ok = append(tmp_path, "--event", "worktree_created", "--ticket", "A-1", "--set", "kind=verify")
    assert ok.returncode == 0
    bad = append(tmp_path, "--event", "worktree_created", "--ticket", "A-1", "--set", "kind=zzz")
    assert bad.returncode == 2


def test_help_documents_base_dir(tmp_path):
    r = run(tmp_path, "--help")
    assert "CLAUDE_HOME" in r.stdout and "/pm/" in r.stdout


def test_torn_last_line_is_healed_on_next_append(tmp_path):
    p = ledger(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text('{"ts": "2026-01-01T00:00:00Z", "event": "claimed", "tick')
    assert append(tmp_path, "--event", "claimed", "--ticket", "A-1").returncode == 0
    out = fold(tmp_path)
    assert out["unparsable_lines"] == 1 and "A-1" in out["tickets"]


def test_reason_capped_at_2000_chars(tmp_path):
    f = tmp_path / "r.md"
    f.write_text("x" * 5000)
    r = append(tmp_path, "--event", "blocked", "--ticket", "A-1", "--reason-file", str(f))
    reason = json.loads(r.stdout)["reason"]
    assert len(reason) == 2000 and reason.endswith("\u2026")


def test_cutoff_prefers_scan_started(tmp_path):
    seed(tmp_path, [
        {"ts": "2026-01-01T05:00:00Z", "event": "checked_in", "scan_complete": True,
         "scan_started": "2026-01-01T04:00:00Z"},
    ])
    assert fold(tmp_path)["cutoff"] == "2026-01-01T04:00:00Z"


def test_owner_claim_clears_agent_until_next_dispatch(tmp_path):
    ev = lambda i, e, **kw: dict({"ts": "2026-01-01T0%d:00:00Z" % i, "event": e, "ticket": "A-1"}, **kw)
    seed(tmp_path, [ev(1, "dispatched", reason="be"), ev(2, "claimed", actor="owner")])
    assert fold(tmp_path)["tickets"]["A-1"]["agent"] is None
    seed(tmp_path, [ev(1, "dispatched", reason="be"), ev(2, "claimed", actor="worker")])
    assert fold(tmp_path)["tickets"]["A-1"]["agent"] == "be"
    seed(tmp_path, [ev(1, "claimed", actor="owner"), ev(2, "dispatched", reason="fe")])
    assert fold(tmp_path)["tickets"]["A-1"]["agent"] == "fe"


def test_validation_rejects_bad_project_ticket_and_set(tmp_path):
    for proj in ("../x", "a..b", "-a", "a/b", "", "x" * 65):
        assert run(tmp_path, "fold", "--project", proj).returncode == 2, proj
    for tk in ("1-2", "A1", "A-", "A-1\n", "a b-1"):
        assert append(tmp_path, "--event", "claimed", "--ticket", tk).returncode == 2, tk
    for val in ("a\nb", "a\x01b", "a\x7fb"):
        r = append(tmp_path, "--event", "claimed", "--ticket", "A-1", "--set", "k=" + val)
        assert r.returncode == 2
    assert not ledger(tmp_path).exists()
    assert append(tmp_path, "--event", "claimed", "--ticket", "AB2-10", project="a.b_c-1").returncode == 0


def test_worker_owner_claim_clears_agent(tmp_path):
    ev = lambda i, e, **kw: dict({"ts": "2026-01-01T0%d:00:00Z" % i, "event": e, "ticket": "A-1"}, **kw)
    seed(tmp_path, [ev(1, "dispatched", reason="be"), ev(2, "claimed", actor="worker:owner")])
    assert fold(tmp_path)["tickets"]["A-1"]["agent"] is None


def test_append_rejects_bad_scan_started(tmp_path):
    r = run(tmp_path, "append", "--project", "p", "--event", "checked_in",
            "--set", "scan_complete=true", "--set", "scan_started=Mon Dec 21")
    assert r.returncode == 2
    assert not ledger(tmp_path).exists()


def test_cutoff_ignores_unparsable_scan_started(tmp_path):
    seed(tmp_path, [{"ts": "2026-01-01T05:00:00Z", "event": "checked_in",
                     "scan_complete": True, "scan_started": "garbage"}])
    assert fold(tmp_path)["cutoff"] == "2026-01-01T05:00:00Z"


def test_worktree_removed_requires_path(tmp_path):
    r = run(tmp_path, "append", "--project", "p", "--event", "worktree_removed",
            "--ticket", "A-1", "--set", "kind=verify")
    assert r.returncode == 2
