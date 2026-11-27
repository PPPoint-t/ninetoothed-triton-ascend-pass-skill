import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "skills/ninetoothed-compiler-review/scripts/review_gate.py"


def pytest_sessionstart(session):
    if hasattr(session.config, "workerinput"):
        raise pytest.UsageError(
            "review_gate tests use the real fixed lock; run pytest serially"
        )


@pytest.fixture
def review_case(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "--no-optional-locks", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout

    git("init", "-b", "main")
    (repo / "source.txt").write_text("initial\n")
    (repo / "deleted.txt").write_text("delete me\n")
    (repo / ".gitignore").write_text("ignored.txt\n")
    git("add", ".")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-m",
        "fixture",
    )
    contract = tmp_path / "contract.json"
    contract.write_text(
        json.dumps(
            {
                "profile": "pass-development",
                "objective": "fixture",
                "acceptance": ["correct"],
                "required_checks": ["tests"],
            }
        )
    )
    evidence = tmp_path / "evidence.txt"
    evidence.write_text("fixture evidence\n")
    policy = tmp_path / "policy.md"
    policy.write_text("fixture policy\n")
    candidate = tmp_path / "candidate"

    def cli(*args):
        return subprocess.run(
            [sys.executable, "-B", str(REVIEW), *map(str, args)],
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            timeout=20,
        )

    def freeze():
        result = cli(
            "freeze",
            "--repo",
            f"compiler={repo}",
            "--output",
            candidate,
            "--contract",
            contract,
            "--evidence",
            evidence,
            "--policy",
            policy,
        )
        assert result.returncode == 0, result.stderr
        manifest = json.loads((candidate / "candidate.json").read_text())
        review = tmp_path / "review.json"
        review.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "candidate_id": manifest["candidate_id"],
                    "profile": "pass-development",
                    "checkpoint": "final",
                    "reviewer_session": "synthetic-test-session",
                    "verdict": "approve",
                    "coverage": [
                        {
                            "id": "correct",
                            "status": "passed",
                            "evidence": ["evidence-0"],
                        }
                    ],
                    "findings": [],
                }
            )
        )
        verification = tmp_path / "verification.json"
        verification.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "candidate_id": manifest["candidate_id"],
                    "checks": [
                        {"id": "tests", "status": "passed", "evidence": ["evidence-0"]}
                    ],
                }
            )
        )
        return manifest, review, verification

    return {
        "repo": repo,
        "git": git,
        "cli": cli,
        "freeze": freeze,
        "candidate": candidate,
        "contract": contract,
        "evidence": evidence,
        "policy": policy,
    }
