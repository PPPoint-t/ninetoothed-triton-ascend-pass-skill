#!/usr/bin/env python3
"""Read summary v2 and emit scoped hypotheses; never run a device or parse CSV."""

# ruff: noqa: E402
import sys

# Do not create __pycache__ in a read-only Skill checkout.
sys.dont_write_bytecode = True

import argparse
import json
import math
import posixpath
import re
import statistics
from pathlib import Path

from mapping_common import (
    DEFAULT_MAPPING,
    finite,
    load_mapping,
    read_json,
    require,
    sha256,
)

CORE_PREFIXES = {"aic": ("aic_", "aicore_"), "aiv": ("aiv_", "aivector_")}


def group_for(source):
    stem = Path(source).stem
    # Producer supports timestamped group exports as well as Group.csv.
    return stem.split("_", 1)[0]


def source_belongs_to(source, task_source):
    """Compare producer path lineage lexically, without reading or resolving it."""
    return (
        isinstance(source, str)
        and bool(source)
        and isinstance(task_source, str)
        and bool(task_source)
        and posixpath.normpath(posixpath.dirname(posixpath.normpath(source)))
        == posixpath.normpath(task_source)
        and Path(source).suffix == ".csv"
    )


def relevant_metric(metric, rule, core):
    return (
        isinstance(metric, dict)
        and isinstance(metric.get("source"), str)
        and isinstance(metric.get("field"), str)
        and (
            metric.get("core_type") == core
            or metric["field"].startswith(CORE_PREFIXES[core])
        )
        and any(
            group_for(metric["source"]) == s["group"]
            and re.fullmatch(s["field_pattern"], metric["field"])
            for s in rule["selectors"]
        )
    )


def validate_summary(summary):
    require(isinstance(summary, dict), "summary must be an object")
    require(
        type(summary.get("schema_version")) is int
        and summary["schema_version"] == 2
        and summary.get("mode") == "compute",
        "expected compute summary v2",
    )
    require(summary.get("status") in ("valid", "partial"), "invalid summary status")
    require(
        isinstance(summary.get("tasks"), list) and summary["tasks"], "missing tasks"
    )
    for field in ("warnings", "unavailable_fields", "profiler_errors"):
        require(isinstance(summary.get(field), list), f"missing {field}")
    require(
        isinstance(summary.get("processed_files"), list)
        and all(isinstance(p, str) for p in summary["processed_files"]),
        "missing/invalid processed_files",
    )
    for unavailable in summary["unavailable_fields"]:
        require(
            isinstance(unavailable, dict)
            and all(
                isinstance(unavailable.get(k), str) and unavailable[k]
                for k in ("source", "field", "reason")
            )
            and unavailable.get("core_type") in CORE_PREFIXES,
            "invalid unavailable field",
        )
    require(isinstance(summary.get("groups"), dict), "missing groups")
    for field in (
        "requested_groups",
        "produced_groups",
        "missing_requested_groups",
        "not_requested_groups",
    ):
        values = summary["groups"].get(field)
        require(
            isinstance(values, list) and all(isinstance(v, str) for v in values),
            f"invalid groups.{field}",
        )


def metric_samples(metric):
    """Require complete, finite, internally consistent evidence for one metric."""
    require(isinstance(metric, dict), "metric must be an object")
    core = metric.get("core_type")
    field = metric.get("field")
    require(
        core in CORE_PREFIXES
        and isinstance(field, str)
        and field.startswith(CORE_PREFIXES[core]),
        "core/field mismatch",
    )
    require(
        metric.get("scope") == "per_core"
        and metric.get("sample_unit") == "cores_in_one_task_not_repeated_launches",
        "invalid metric scope",
    )
    require(
        isinstance(metric.get("source"), str) and metric["source"],
        "missing metric source",
    )
    for key in ("missing_rows", "na_rows", "invalid_rows"):
        require(metric.get(key) == [], f"metric has {key}")
    require(not metric.get("out_of_range_rows"), "out-of-range metric")
    samples = metric.get("samples")
    require(isinstance(samples, list) and samples, "missing samples (possibly compact)")
    require(not metric.get("samples_omitted"), "compact metric samples omitted")
    scale = metric.get("scale")
    require(finite(scale) and scale > 0, "invalid scale")
    require(isinstance(metric.get("unit"), str), "missing unit")
    rows, values = set(), []
    for sample in samples:
        require(isinstance(sample, dict), "invalid sample")
        row = sample.get("row")
        require(
            type(row) is int and row > 0 and row not in rows, "duplicate/invalid row"
        )
        rows.add(row)
        value = sample.get("value")
        require(finite(value) and value >= 0, "invalid sample value")
        require(not sample.get("out_of_range"), "out-of-range sample")
        require(
            finite(sample.get("time_us")) and sample["time_us"] > 0,
            "missing active core time",
        )
        if "raw_value" in sample:
            require(
                finite(sample["raw_value"])
                and math.isclose(
                    sample["raw_value"] * scale, value, rel_tol=1e-9, abs_tol=1e-9
                ),
                "scale/value mismatch",
            )
        if field.endswith("_ratio"):
            require(
                metric["unit"] == "%" and value <= 100, "invalid/out-of-range ratio"
            )
        values.append(value)
    expected = {
        "count": len(values),
        "min": min(values),
        "max": max(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "stdev_population": statistics.pstdev(values),
    }
    stats = metric.get("statistics")
    require(
        isinstance(stats, dict) and type(stats.get("count")) is int,
        "invalid statistics",
    )
    for key, value in expected.items():
        require(
            finite(stats.get(key))
            and math.isclose(stats[key], value, rel_tol=1e-8, abs_tol=1e-8),
            f"sample/statistics mismatch: {key}",
        )
    return samples


def evaluate(rule, metrics):
    """All inputs here belong to one task and one core type, never pooled."""
    roles = {}
    for metric in metrics:
        for selector in rule["selectors"]:
            if group_for(metric["source"]) == selector["group"] and re.fullmatch(
                selector["field_pattern"], metric["field"]
            ):
                roles.setdefault(selector["role"], []).append(metric)
    if rule["mode"] == "dominance":
        primary, other = {
            "scalar-overhead": ("scalar", ("compute", "mte2")),
            "memory-bound": ("mte2", ("compute",)),
            "compute-bound": ("compute", ("mte2",)),
        }[rule["symptom"]]
        require(
            primary in roles and all(k in roles for k in other),
            "missing required metrics",
        )
        selected = [m for key in (primary, *other) for m in roles[key]]
    else:
        require(roles, "missing required metrics")
        selected = [m for group in roles.values() for m in group]
    keyed = [
        {
            (s["row"], str(s.get("block_id")), str(s.get("sub_block_id"))): s["value"]
            for s in metric["samples"]
        }
        for metric in selected
    ]
    require(len({m["source"] for m in selected}) == 1, "mixed metric sources")
    require(
        len({(m["source"], m["field"]) for m in selected}) == len(selected),
        "duplicate metric identity",
    )
    require(
        all(set(v) == set(keyed[0]) for v in keyed), "inconsistent core sample sets"
    )
    if rule["mode"] == "dominance":
        # Ratios are comparable only when they refer to the same exported table.

        def maximum(group, key):
            return max(
                s["value"]
                for m in roles[group]
                for s in m["samples"]
                if (s["row"], str(s.get("block_id")), str(s.get("sub_block_id"))) == key
            )

        matched = any(
            maximum(primary, key) > max(maximum(k, key) for k in other)
            for key in keyed[0]
        )
    elif rule["mode"] == "spread":
        require(all(m["unit"] == "us" for m in selected), "invalid time unit")
        matched = any(len(v) > 1 and max(v.values()) > min(v.values()) for v in keyed)
    else:
        matched = any(value > 0 for values in keyed for value in values.values())
    return matched, selected


def map_summary(summary, mapping):
    validate_summary(summary)
    results, seen, report_sources = [], set(), set()
    for index, task in enumerate(summary["tasks"]):
        require(isinstance(task, dict), "task must be an object")
        identity = {
            key: task.get(key)
            for key in ("op_name", "device_id", "launch_index", "source")
        }
        key = tuple(identity.values())
        require(
            all(isinstance(v, (str, int, type(None))) for v in key),
            "invalid task identity",
        )
        require(key not in seen, "duplicate task identity")
        seen.add(key)
        if isinstance(task.get("source"), str) and task["source"]:
            report_source = posixpath.normpath(task["source"])
            require(
                report_source not in report_sources, "report source reused across tasks"
            )
            report_sources.add(report_source)
        require(isinstance(task.get("metrics"), list), "missing task metrics")
        for field in ("captured_groups", "missing_groups", "not_requested_groups"):
            require(isinstance(task.get(field), list), f"missing task {field}")
        item = {
            "task_index": index,
            **identity,
            "hypotheses": [],
            "rejected": [],
            "unavailable": [
                {"symptom": r["symptom"], "reason": r["boundary"]}
                for r in mapping["signal_rules"]
                if r["mode"] == "external"
            ],
        }
        bound = (
            isinstance(identity["op_name"], str)
            and bool(identity["op_name"])
            and isinstance(identity["source"], str)
            and bool(identity["source"])
            and type(identity["device_id"]) is int
            and identity["device_id"] >= 0
            and type(identity["launch_index"]) is int
            and identity["launch_index"] >= 0
        )
        usable, invalid = [], []
        for metric_index, metric in enumerate(task["metrics"]):
            try:
                metric_samples(metric)
                require(
                    source_belongs_to(metric["source"], task.get("source")),
                    "metric source does not belong to task",
                )
                require(
                    metric["source"] in summary["processed_files"],
                    "metric source not in processed_files",
                )
                group = group_for(metric["source"])
                require(
                    group in task["captured_groups"]
                    and group in summary["groups"]["produced_groups"],
                    "group not captured",
                )
                require(
                    group not in task["missing_groups"]
                    and group not in task["not_requested_groups"]
                    and group not in summary["groups"]["not_requested_groups"]
                    and group in summary["groups"]["requested_groups"]
                    and group not in summary["groups"]["missing_requested_groups"],
                    "group missing or not requested",
                )
                affected = [
                    u
                    for u in summary["unavailable_fields"]
                    if isinstance(u, dict)
                    and u.get("source") == metric["source"]
                    and u.get("field") == metric["field"]
                    and u.get("core_type") == metric["core_type"]
                ]
                require(not affected, "metric marked unavailable")
                usable.append(
                    {**metric, "json_pointer": f"/tasks/{index}/metrics/{metric_index}"}
                )
            except (ValueError, TypeError, KeyError) as exc:
                invalid.append(metric)
                item["rejected"].append(
                    {"metric_index": metric_index, "reason": str(exc)}
                )
        for core in CORE_PREFIXES:
            own = [m for m in usable if m["core_type"] == core]
            for rule in mapping["signal_rules"]:
                if rule["mode"] == "external":
                    continue
                try:
                    require(bound, "unbound task/kernel/device/launch identity")
                    require(
                        not summary["profiler_errors"],
                        "profiler errors require investigation",
                    )
                    require(
                        not any(
                            source_belongs_to(u["source"], task.get("source"))
                            and relevant_metric(u, rule, core)
                            for u in summary["unavailable_fields"]
                        ),
                        "relevant unavailable field omitted from metrics",
                    )
                    require(
                        not any(relevant_metric(m, rule, core) for m in invalid),
                        "invalid relevant metric; cannot replace it with zero or omit it",
                    )
                    matched, evidence = evaluate(rule, own)
                    if not matched:
                        continue
                    knowledge = [
                        e
                        for e in mapping["knowledge"]
                        if rule["symptom"] in e["symptoms"]
                    ]
                    item["hypotheses"].append(
                        {
                            "rule_id": rule["id"],
                            "symptom": rule["symptom"],
                            "symptom_basis": "hypothesis",
                            "core_type": core,
                            "boundary": rule["boundary"],
                            "evidence": evidence,
                            "wiki_ids": [e["wiki_id"] for e in knowledge],
                            "knowledge": knowledge,
                        }
                    )
                except (ValueError, TypeError, KeyError) as exc:
                    item["rejected"].append(
                        {"rule_id": rule["id"], "core_type": core, "reason": str(exc)}
                    )
        results.append(item)
    return {
        "schema_version": 1,
        "summary_status": summary["status"],
        "symptom_basis": "hypothesis",
        "warnings": summary["warnings"],
        "tasks": results,
        "wiki_ids": sorted(
            {wid for t in results for h in t["hypotheses"] for wid in h["wiki_ids"]}
        ),
        "requires_mapping_check": True,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    args = parser.parse_args(argv)
    try:
        result = map_summary(read_json(args.summary), load_mapping(args.mapping))
        result.update(
            summary_sha256=sha256(args.summary), mapping_sha256=sha256(args.mapping)
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
