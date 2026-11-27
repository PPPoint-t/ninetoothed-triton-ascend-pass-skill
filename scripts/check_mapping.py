#!/usr/bin/env python3
"""Check mapping schema, Wiki metadata and compiler AST symbols without imports."""

# ruff: noqa: E402
import sys

# Read-only CLI includes Python import side effects, even without python -B.
sys.dont_write_bytecode = True

import argparse
import ast
import json
import os
import re
from pathlib import Path

from mapping_common import (
    DEFAULT_MAPPING,
    DEFAULT_SCHEMA,
    load_mapping,
    require,
    sha256,
)


def yaml_list(text, key):
    """Read only the Wiki's flat, unquoted controlled-list/frontmatter format.

    Fail on unsupported syntax; this is deliberately not a YAML parser and
    never imports Wiki packages or executes archived code.
    """
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line == key + ":"]
    require(len(starts) == 1, f"missing/duplicate flat YAML list: {key}")
    result = []
    for line in lines[starts[0] + 1 :]:
        if not line.startswith(("-", " ")):
            break
        require(
            re.fullmatch(r"- [a-z][a-z0-9-]*", line), f"unsupported YAML list: {key}"
        )
        result.append(line[2:])
    require(result and len(set(result)) == len(result), f"invalid YAML list: {key}")
    return result


def symbol_exists(tree, qualified):
    nodes = tree.body
    for part in qualified.split("."):
        found = [
            n
            for n in nodes
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == part
        ]
        if len(found) != 1:
            return False
        nodes = found[0].body
    return True


def check(mapping_path, schema_path, wiki_root, ninetoothed_root):
    data = load_mapping(mapping_path, schema_path)
    wiki, compiler = Path(wiki_root).resolve(), Path(ninetoothed_root).resolve()
    vocabulary = wiki / "data/vocabulary.yaml"
    require(
        set(yaml_list(vocabulary.read_text(), "symptoms")) == set(data["symptoms"]),
        "Wiki symptom vocabulary mismatch",
    )
    actual = {}
    for kind in ("pattern", "technique"):
        for page in sorted((wiki / f"wiki/{kind}s").glob("*.md")):
            chunks = page.read_text().split("---", 2)
            require(
                len(chunks) == 3 and not chunks[0].strip(), "invalid Wiki frontmatter"
            )
            meta = chunks[1]
            ids = re.findall(r"^id: ([a-z0-9-]+)$", meta, re.M)
            kinds = re.findall(r"^kind: ([a-z]+)$", meta, re.M)
            require(
                len(ids) == 1 and kinds == [kind], f"invalid Wiki ID/kind: {page.name}"
            )
            require(ids[0] not in actual, "duplicate Wiki ID")
            actual[ids[0]] = (kind, yaml_list(meta, "symptoms"), sha256(page))
    require(
        set(actual) == {e["wiki_id"] for e in data["knowledge"]},
        "mapping must cover every Wiki pattern and technique",
    )
    require(
        sum(e["kind"] == "pattern" for e in data["knowledge"]) == 9
        and sum(e["kind"] == "technique" for e in data["knowledge"]) == 4,
        "expected nine patterns and four techniques",
    )
    verified = []
    for entry in data["knowledge"]:
        kind, symptoms, page_hash = actual[entry["wiki_id"]]
        require(
            kind == entry["kind"] and set(symptoms) == set(entry["symptoms"]),
            f"stale Wiki mapping: {entry['wiki_id']}",
        )
        targets = []
        for target in entry["targets"]:
            relative = Path(target["path"])
            require(
                not relative.is_absolute()
                and relative.parts[:2] == ("src", "ninetoothed")
                and ".." not in relative.parts
                and relative.suffix == ".py",
                "invalid source path",
            )
            path = compiler / relative
            require(path.resolve().is_relative_to(compiler), "source path escapes root")
            tree = ast.parse(path.read_text(encoding="utf-8"))
            require(
                symbol_exists(tree, target["qualified_symbol"]),
                f"missing compiler symbol: {relative}:{target['qualified_symbol']}",
            )
            targets.append({**target, "sha256": sha256(path)})
        verified.append(
            {"wiki_id": entry["wiki_id"], "wiki_sha256": page_hash, "targets": targets}
        )
    return {
        "status": "valid",
        "patterns": 9,
        "techniques": 4,
        "symptoms": 7,
        "mapping_sha256": sha256(mapping_path),
        "verified": verified,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--wiki-root", default=os.environ.get("NT_WIKI_ROOT"))
    parser.add_argument(
        "--ninetoothed-root", default=os.environ.get("NT_NINETOOTHED_ROOT")
    )
    parser.add_argument(
        "--details", action="store_true", help="include all verified bindings"
    )
    args = parser.parse_args(argv)
    try:
        require(
            args.wiki_root and args.ninetoothed_root,
            "supply --wiki-root/--ninetoothed-root or NT_WIKI_ROOT/NT_NINETOOTHED_ROOT",
        )
        result = check(args.mapping, args.schema, args.wiki_root, args.ninetoothed_root)
        if not args.details:
            result["symbols"] = sum(len(e["targets"]) for e in result.pop("verified"))
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (ValueError, OSError, SyntaxError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
