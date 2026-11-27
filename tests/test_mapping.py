"""Offline evidence, scope, portability and actual external symbol contracts."""

import copy
import json
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import pytest
from check_mapping import check
from check_mapping import main as check_main
from map_profile import map_summary
from mapping_common import DEFAULT_MAPPING, DEFAULT_SCHEMA, load_mapping

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def external_roots():
    parent = ROOT.parent
    wiki = Path(os.environ.get("NT_WIKI_ROOT", parent / "KDA-NT/CompilerWiki-Ascend"))
    compiler = Path(os.environ.get("NT_NINETOOTHED_ROOT", parent / "ninetoothed"))
    assert wiki.is_dir() and compiler.is_dir(), (
        "set NT_WIKI_ROOT and NT_NINETOOTHED_ROOT"
    )
    return wiki, compiler


def metric(field, values, core="aiv"):
    return {
        "field": field,
        "core_type": core,
        "source": "task/PipeUtilization_1.csv",
        "scope": "per_core",
        "sample_unit": "cores_in_one_task_not_repeated_launches",
        "unit": "us" if "time(us)" in field else "%",
        "scale": 1,
        "missing_rows": [],
        "na_rows": [],
        "invalid_rows": [],
        "out_of_range_rows": [],
        "statistics": {
            "count": len(values),
            "min": min(values),
            "max": max(values),
            "mean": statistics.mean(values),
            "median": statistics.median(values),
            "stdev_population": statistics.pstdev(values),
        },
        "samples": [
            {
                "row": i + 2,
                "block_id": i,
                "sub_block_id": 0,
                "raw_value": v,
                "value": v,
                "time_us": 10,
            }
            for i, v in enumerate(values)
        ],
    }


def summary():
    return {
        "schema_version": 2,
        "mode": "compute",
        "status": "valid",
        "capture": {},
        "warnings": [],
        "unavailable_fields": [],
        "profiler_errors": [],
        "profiler_warnings": [],
        "profiler_findings": {"roofline": [], "performance": []},
        "processed_files": ["task/PipeUtilization_1.csv"],
        "analysis_argv": [],
        "parser_sha256": "a" * 64,
        "notes": [],
        "inventory": [],
        "inventory_summary": {"total_files": 0, "total_bytes": 0, "by_suffix": {}},
        "headline": {
            "kernels": [
                {
                    "op_name": "example",
                    "device_id": 7,
                    "op_type": "Vector",
                    "launches": 1,
                    "task_duration_us": metric("aiv_time(us)", [12])["statistics"],
                    "launch_duration_us": [12],
                    "block_dim": 2,
                    "mix_block_dim": None,
                    "current_freq_mhz": None,
                    "rated_freq_mhz": None,
                    "frequency_ratio_pct": None,
                    "core_time_us": {},
                    "pipeline_ratios": {},
                    "pipeline_time_us": {},
                    "dominant_pipe": None,
                    "memory_bound": {},
                    "vector_bound": {},
                    "top_bandwidths": {},
                    "cache_hit_rates": {},
                    "top_wait_ratios": {},
                    "top_stalls_us": {},
                    "top_throughput": {},
                    "memory_traffic": {},
                    "derived": {},
                }
            ]
        },
        "groups": {
            "requested": ["PipeUtilization"],
            "requested_groups": ["PipeUtilization"],
            "produced_groups": ["PipeUtilization"],
            "missing_requested_groups": [],
            "not_requested_groups": [],
            "other_requested": [],
            "basis": "explicit",
        },
        "tasks": [
            {
                "op_name": "example",
                "device_id": 7,
                "launch_index": 1,
                "source": "task",
                "op_basic_info": {},
                "op_type": "Vector",
                "task_duration_us": 12,
                "block_dim": 2,
                "mix_block_dim": None,
                "pid": None,
                "current_freq_mhz": None,
                "rated_freq_mhz": None,
                "runtime_context": {},
                "core_time_us": {},
                "derived": [],
                "captured_groups": ["PipeUtilization"],
                "missing_groups": [],
                "not_requested_groups": [],
                "metrics": [
                    metric("aiv_mte2_ratio", [80, 90]),
                    metric("aiv_vec_ratio", [10, 20]),
                    metric("aiv_time(us)", [8, 10]),
                ],
            }
        ],
    }


def route(data):
    return map_summary(data, load_mapping())


def hypotheses(result):
    return [h for task in result["tasks"] for h in task["hypotheses"]]


def test_real_wiki_and_compiler_bindings(external_roots):
    wiki, compiler = external_roots
    result = check(DEFAULT_MAPPING, DEFAULT_SCHEMA, wiki, compiler)
    assert (result["patterns"], result["techniques"], result["symptoms"]) == (9, 4, 7)
    assert all(len(t["sha256"]) == 64 for e in result["verified"] for t in e["targets"])


def test_fixture_tracks_real_summary_v2_required_fields():
    profiler = Path(
        os.environ.get("MSOPPROF_SKILL", ROOT.parent / "KDA/msopprof-report-skill")
    )
    schema = json.loads((profiler / "schemas/summary.schema.json").read_text())
    value = summary()
    assert (
        schema["properties"]["schema_version"]["const"] == value["schema_version"] == 2
    )
    assert set(schema["required"]) <= value.keys()
    definitions = schema["definitions"]
    for task in value["tasks"]:
        assert set(definitions["task"]["required"]) <= task.keys()
        for m in task["metrics"]:
            assert set(definitions["metric"]["required"]) <= m.keys()
            for sample in m["samples"]:
                assert set(definitions["sample"]["required"]) <= sample.keys()
    assert (
        set(definitions["headline_kernel"]["required"])
        <= value["headline"]["kernels"][0].keys()
    )


def test_default_roots_are_explicit(monkeypatch, capsys):
    monkeypatch.delenv("NT_WIKI_ROOT", raising=False)
    monkeypatch.delenv("NT_NINETOOTHED_ROOT", raising=False)
    assert check_main([]) == 2
    assert "supply" in capsys.readouterr().out


def test_schema_and_stale_references_rejected(tmp_path, external_roots):
    wiki, compiler = external_roots
    for change in ("symbol", "wiki", "symptom", "unknown", "state"):
        data = load_mapping()
        entry = data["knowledge"][0]
        if change == "symbol":
            entry["targets"][0]["qualified_symbol"] = "DoesNotExist"
        elif change == "wiki":
            entry["wiki_id"] = "pattern-does-not-exist"
        elif change == "symptom":
            entry["symptoms"] = ["invented-symptom"]
        elif change == "unknown":
            entry["implementation_status"] = "accepted"
        else:
            entry["targets"][0]["capability"] = "implemented"
        path = tmp_path / f"{change}.json"
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError):
            check(path, DEFAULT_SCHEMA, wiki, compiler)


def test_positive_scope_and_evidence():
    result = route(summary())
    found = hypotheses(result)
    assert {h["symptom"] for h in found} == {"memory-bound", "core-imbalance"}
    assert all(
        h["symptom_basis"] == "hypothesis" and h["core_type"] == "aiv" for h in found
    )
    assert all(
        e["json_pointer"].startswith("/tasks/0/metrics/")
        for h in found
        for e in h["evidence"]
    )
    assert {v["symptom"] for v in result["tasks"][0]["unavailable"]} == {
        "launch-overhead",
        "resource-limit",
    }


@pytest.mark.parametrize(
    "field", ["missing_rows", "na_rows", "invalid_rows", "out_of_range_rows"]
)
def test_missing_na_invalid_rows_do_not_route(field):
    data = summary()
    data["tasks"][0]["metrics"][0][field] = [2]
    assert "memory-bound" not in {h["symptom"] for h in hypotheses(route(data))}


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "compact",
        "count",
        "ratio",
        "scale",
        "nan",
        "core",
        "rows",
        "unit",
        "source",
        "group",
        "unavailable",
    ],
)
def test_bad_metric_does_not_create_memory_hypothesis(mutation):
    data = summary()
    task = data["tasks"][0]
    m = task["metrics"][0]
    if mutation == "missing":
        task["metrics"].pop(0)
    elif mutation == "compact":
        m["samples"] = []
        m["samples_omitted"] = 2
        data["compact"] = True
    elif mutation == "count":
        m["statistics"]["count"] = 3
    elif mutation == "ratio":
        task["metrics"][0] = metric("aiv_mte2_ratio", [110, 120])
    elif mutation == "scale":
        m["scale"] = 100
    elif mutation == "nan":
        m["samples"][0]["value"] = float("nan")
    elif mutation == "core":
        m["core_type"] = "aic"
    elif mutation == "rows":
        m["samples"][0]["row"] = 99
    elif mutation == "unit":
        m["unit"] = "ratio"
    elif mutation == "source":
        m["source"] = "other/PipeUtilization_1.csv"
    elif mutation == "group":
        task["missing_groups"] = ["PipeUtilization"]
    else:
        data["unavailable_fields"] = [
            {
                "source": m["source"],
                "field": m["field"],
                "core_type": "aiv",
                "reason": "no_numeric_values_in_active_rows",
            }
        ]
    assert "memory-bound" not in {h["symptom"] for h in hypotheses(route(data))}


def test_zero_is_valid_and_partial_dimensions_remain_usable():
    data = summary()
    data["status"] = "partial"
    data["groups"]["missing_requested_groups"] = ["Memory"]
    data["tasks"][0]["metrics"][1] = metric("aiv_vec_ratio", [0, 0])
    result = route(data)
    assert "memory-bound" in {h["symptom"] for h in hypotheses(result)}
    assert not any(r.get("metric_index") == 1 for r in result["tasks"][0]["rejected"])


def test_tasks_devices_launches_and_cores_not_pooled():
    data = summary()
    second = copy.deepcopy(data["tasks"][0])
    second.update(device_id=8, launch_index=2, source="task2")
    second["metrics"] = [
        metric("aic_mte2_ratio", [5, 5], "aic"),
        metric("aic_cube_ratio", [90, 90], "aic"),
    ]
    for m in second["metrics"]:
        m["source"] = "task2/PipeUtilization_1.csv"
    data["processed_files"].append("task2/PipeUtilization_1.csv")
    data["tasks"].append(second)
    result = route(data)
    assert {h["symptom"] for h in result["tasks"][0]["hypotheses"]} == {
        "memory-bound",
        "core-imbalance",
    }
    assert {h["symptom"] for h in result["tasks"][1]["hypotheses"]} == {"compute-bound"}
    assert all(h["core_type"] == "aic" for h in result["tasks"][1]["hypotheses"])
    data["tasks"][0]["metrics"][1] = metric("aic_cube_ratio", [90, 90], "aic")
    assert "memory-bound" not in {
        h["symptom"] for h in route(data)["tasks"][0]["hypotheses"]
    }


def test_errors_unbound_identity_and_duplicate_tasks():
    for mutation in ("error", "identity"):
        data = summary()
        if mutation == "error":
            data["profiler_errors"] = ["capture error"]
        else:
            data["tasks"][0]["device_id"] = None
        assert not hypotheses(route(data))
    data = summary()
    data["tasks"].append(copy.deepcopy(data["tasks"][0]))
    with pytest.raises(ValueError, match="duplicate task"):
        route(data)
    data["tasks"][1]["device_id"] = 8
    with pytest.raises(ValueError, match="source reused"):
        route(data)


def test_relevant_invalid_operand_cannot_be_omitted_and_duplicates_reject():
    data = summary()
    bad = metric("aiv_cube_ratio", [99, 99])
    bad["na_rows"] = [2]
    data["tasks"][0]["metrics"].append(bad)
    assert "memory-bound" not in {h["symptom"] for h in hypotheses(route(data))}
    data = summary()
    data["tasks"][0]["metrics"].append(copy.deepcopy(data["tasks"][0]["metrics"][0]))
    assert "memory-bound" not in {h["symptom"] for h in hypotheses(route(data))}


@pytest.mark.parametrize("kind", ["na", "missing"])
def test_all_unavailable_alternative_omitted_by_real_producer_blocks_rule(kind):
    data = summary()
    data["status"] = "partial"
    data["unavailable_fields"] = [
        {
            "source": "task/PipeUtilization_1.csv",
            "field": "aiv_cube_ratio",
            "core_type": "aiv",
            "reason": "no_numeric_values_in_active_rows",
            "rows": [2, 3],
            "missing_rows": [2, 3] if kind == "missing" else [],
            "na_rows": [2, 3] if kind == "na" else [],
        }
    ]
    result = route(data)
    assert "memory-bound" not in {h["symptom"] for h in hypotheses(result)}
    assert any(
        "omitted from metrics" in r["reason"] for r in result["tasks"][0]["rejected"]
    )
    data["unavailable_fields"][0]["source"] = "other-task/PipeUtilization_1.csv"
    assert "memory-bound" in {h["symptom"] for h in hypotheses(route(data))}
    data["unavailable_fields"][0].update(
        source="task/PipeUtilization_1.csv", field="aic_cube_ratio", core_type="aic"
    )
    assert "memory-bound" in {h["symptom"] for h in hypotheses(route(data))}


def test_task_source_lineage_and_processed_files_are_required():
    data = summary()
    copied = copy.deepcopy(data["tasks"][0])
    copied.update(source="other-task", device_id=8, launch_index=2)
    data["tasks"].append(copied)
    result = route(data)
    assert result["tasks"][0]["hypotheses"]
    assert not result["tasks"][1]["hypotheses"]
    assert any("does not belong" in r["reason"] for r in result["tasks"][1]["rejected"])
    data = summary()
    data["processed_files"] = []
    assert not hypotheses(route(data))


def test_portable_and_absolute_lineage_are_checked_without_reading_csv():
    for source in (".", "reports/kernel/1", "/capture/reports/kernel/1"):
        data = summary()
        data["tasks"][0]["source"] = source
        for m in data["tasks"][0]["metrics"]:
            m["source"] = str(Path(source) / "PipeUtilization_1.csv")
        data["processed_files"] = [str(Path(source) / "PipeUtilization_1.csv")]
        assert "memory-bound" in {h["symptom"] for h in hypotheses(route(data))}
        data["unavailable_fields"] = [
            {
                "source": str(Path(source) / "PipeUtilization_1.csv"),
                "field": "aiv_cube_ratio",
                "core_type": "aiv",
                "reason": "no_numeric_values_in_active_rows",
                "na_rows": [2, 3],
            }
        ]
        assert "memory-bound" not in {h["symptom"] for h in hypotheses(route(data))}


def test_unrepresentable_sample_is_rejected_without_overflow():
    data = summary()
    data["tasks"][0]["metrics"][0]["samples"][0]["value"] = 10**1000
    assert "memory-bound" not in {h["symptom"] for h in hypotheses(route(data))}


@pytest.mark.parametrize(
    "field", ["captured_groups", "missing_groups", "not_requested_groups"]
)
def test_required_group_validity(field):
    data = summary()
    data["tasks"][0][field] = [] if field == "captured_groups" else ["PipeUtilization"]
    assert not hypotheses(route(data))


def test_cli_does_not_write_bytecode_without_interpreter_flags(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("map_profile.py", "mapping_common.py", "check_mapping.py"):
        shutil.copyfile(ROOT / "scripts" / name, scripts / name)
    shutil.copytree(ROOT / "mappings", tmp_path / "mappings")
    source = tmp_path / "summary.json"
    source.write_text(json.dumps(summary()))
    before = {p.relative_to(tmp_path) for p in tmp_path.rglob("*")}
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    for name, arguments, expected in [
        ("map_profile.py", ["--summary", str(source)], 0),
        ("check_mapping.py", [], 2),
    ]:
        env.pop("NT_WIKI_ROOT", None)
        env.pop("NT_NINETOOTHED_ROOT", None)
        result = subprocess.run(
            [sys.executable, str(scripts / name), *arguments],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == expected, result.stderr
    assert before == {p.relative_to(tmp_path) for p in tmp_path.rglob("*")}


def test_cli_stdout_only_and_rejects_invalid_json(tmp_path):
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(summary()))
    command = [
        sys.executable,
        "-B",
        str(ROOT / "scripts/map_profile.py"),
        "--summary",
        str(path),
    ]
    before = set(tmp_path.iterdir())
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["wiki_ids"]
    assert set(tmp_path.iterdir()) == before
    path.write_text('{"schema_version":2,"schema_version":2}')
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert result.returncode == 2 and "duplicate JSON" in result.stdout
