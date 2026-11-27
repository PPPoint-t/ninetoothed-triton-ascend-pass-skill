"""Real Git and public CLI contracts; never relocate or remove the review lock."""

import hashlib
import importlib.util
import json
import os
import signal
import sys
from pathlib import Path

import pytest
from conftest import REVIEW


def test_dirty_snapshot_and_normal_gate(review_case):
    c = review_case
    (c["repo"] / "source.txt").write_text("index\n")
    c["git"]("add", "source.txt")
    (c["repo"] / "source.txt").write_text("worktree\n")
    (c["repo"] / "new.txt").write_text("untracked\n")
    (c["repo"] / "ignored.txt").write_text("ignored\n")
    (c["repo"] / "deleted.txt").unlink()
    (c["repo"] / "source.txt").chmod(0o755)
    manifest, review, verification = c["freeze"]()
    assert manifest["schema"] == 2
    identity = dict(manifest)
    identity.pop("candidate_id")
    canonical = json.dumps(
        identity, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    assert hashlib.sha256(canonical.encode()).hexdigest() == manifest["candidate_id"]
    assert (c["candidate"] / "trees/compiler/source.txt").read_text() == "worktree\n"
    assert (c["candidate"] / "index-trees/compiler/source.txt").read_text() == "index\n"
    assert (c["candidate"] / "trees/compiler/new.txt").exists()
    assert not (c["candidate"] / "trees/compiler/deleted.txt").exists()
    assert not (c["candidate"] / "trees/compiler/ignored.txt").exists()
    assert (
        c["cli"]("check", "--candidate", c["candidate"]).stdout.strip()
        == manifest["candidate_id"]
    )
    result = c["cli"](
        "gate",
        "--candidate",
        c["candidate"],
        "--review",
        review,
        "--verification",
        verification,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "审查与验证门禁通过：" + manifest["candidate_id"]


@pytest.mark.parametrize(
    "mutation",
    [
        "worktree",
        "index",
        "untracked",
        "deleted",
        "mode",
        "evidence",
        "policy",
        "contract",
    ],
)
def test_stale_inputs_return_two(review_case, mutation):
    c = review_case
    c["freeze"]()
    source = c["repo"] / "source.txt"
    if mutation in {"worktree", "index"}:
        source.write_text("changed\n")
        if mutation == "index":
            c["git"]("add", "source.txt")
            source.write_text("initial\n")
    elif mutation == "untracked":
        (c["repo"] / "new.txt").write_text("new\n")
    elif mutation == "deleted":
        source.unlink()
    elif mutation == "mode":
        source.chmod(0o755)
    else:
        c[mutation].write_text("changed\n")
    result = c["cli"]("check", "--candidate", c["candidate"])
    assert result.returncode == 2
    assert "未完成" in result.stderr


@pytest.mark.parametrize("mutation", ["tree", "manifest", "extra", "index"])
def test_snapshot_tampering_returns_two(review_case, mutation):
    c = review_case
    c["freeze"]()
    paths = {
        "tree": "trees/compiler/source.txt",
        "manifest": "candidate.json",
        "extra": "unexpected.log",
        "index": "index-trees/compiler/source.txt",
    }
    path = c["candidate"] / paths[mutation]
    if path.exists():
        path.chmod(0o644)
    path.write_text("tampered")
    assert c["cli"]("check", "--candidate", c["candidate"]).returncode == 2


@pytest.mark.parametrize(
    "mutation",
    [
        "checkpoint",
        "profile",
        "candidate",
        "schema",
        "coverage",
        "evidence",
        "finding",
        "json",
        "checks",
    ],
)
def test_invalid_report_returns_two(review_case, mutation):
    c = review_case
    _, review, verification = c["freeze"]()
    data = json.loads(review.read_text())
    if mutation in {"checkpoint", "profile", "schema"}:
        data.pop(mutation)
    elif mutation == "candidate":
        data["candidate_id"] = "0" * 64
    elif mutation == "coverage":
        data["coverage"] = []
    elif mutation == "evidence":
        data["coverage"][0]["evidence"] = ["not-frozen"]
    elif mutation == "finding":
        data["findings"] = [
            {
                "id": "R1",
                "location": "source.txt:1",
                "claim": "bug",
                "trigger": "input",
                "blocking": True,
                "disposition": "open",
            }
        ]
    elif mutation == "checks":
        checks = json.loads(verification.read_text())
        checks["checks"] = []
        verification.write_text(json.dumps(checks))
    review.write_text("{" if mutation == "json" else json.dumps(data))
    assert (
        c["cli"](
            "gate",
            "--candidate",
            c["candidate"],
            "--review",
            review,
            "--verification",
            verification,
        ).returncode
        == 2
    )


def test_real_lock_contention(review_case):
    spec = importlib.util.spec_from_file_location("review_test_lock", REVIEW)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    c = review_case
    c["freeze"]()
    path = Path.home() / ".cache/ninetoothed-compiler-review/workflow.lock"
    with module.workflow_lock():
        inode = path.stat().st_ino
        result = c["cli"]("check", "--candidate", c["candidate"])
        assert result.returncode == 2 and "占用" in result.stderr
    assert path.stat().st_ino == inode
    assert c["cli"]("check", "--candidate", c["candidate"]).returncode == 0


def test_guard_inherits_descriptor_and_exit_codes(review_case):
    c = review_case
    c["freeze"]()
    code = """import os, pathlib, subprocess, sys
lock = str(pathlib.Path.home() / '.cache/ninetoothed-compiler-review/workflow.lock')
fds = []
for item in pathlib.Path('/proc/self/fd').iterdir():
    try:
        if os.readlink(item) == lock: fds.append(int(item.name))
    except FileNotFoundError: pass
assert fds, 'guard child did not inherit lock'
result = subprocess.run([sys.executable, '-B', sys.argv[1], 'check', '--candidate', sys.argv[2]], capture_output=True)
assert result.returncode == 2
print('inherited lock verified')
"""
    result = c["cli"](
        "guard", "--", sys.executable, "-B", "-c", code, REVIEW, c["candidate"]
    )
    assert result.returncode == 0, result.stderr
    assert "inherited lock verified" in result.stdout
    assert (
        c["cli"]("guard", "--", sys.executable, "-c", "raise SystemExit(7)").returncode
        == 7
    )
    signal_code = f"import os; os.kill(os.getpid(), {int(signal.SIGTERM)})"
    assert c["cli"]("guard", "--", sys.executable, "-c", signal_code).returncode == 143
    assert "HOME" in os.environ
