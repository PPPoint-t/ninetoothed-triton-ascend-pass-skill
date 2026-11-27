"""Small, fail-closed JSON Schema subset used by the mapping assets (stdlib)."""

import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAPPING = ROOT / "mappings/ascend-optimization-map.json"
DEFAULT_SCHEMA = ROOT / "mappings/schema.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"nonfinite JSON number: {value}")

    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_constant=invalid,
    )


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def validate(value, schema, root=None, location="$", *, strict=True):
    """Validate the documented subset; unsupported assertion keywords fail closed.

    This is not a general JSON Schema implementation. External schemas are not
    passed here; the checked-in mapping schema exclusively uses this subset.
    """
    root = schema if root is None else root
    supported = {
        "$schema",
        "$id",
        "$ref",
        "title",
        "description",
        "definitions",
        "type",
        "const",
        "enum",
        "required",
        "properties",
        "additionalProperties",
        "items",
        "minItems",
        "maxItems",
        "uniqueItems",
        "minLength",
        "pattern",
        "minimum",
        "maximum",
    }
    if strict:
        require(
            not set(schema) - supported, f"unsupported schema keyword at {location}"
        )
    if "$ref" in schema:
        ref = schema["$ref"]
        require(
            ref.startswith("#/definitions/"), "only local definition refs supported"
        )
        return validate(value, root["definitions"][ref.split("/")[-1]], root, location)
    types = schema.get("type")
    if types:
        types = [types] if isinstance(types, str) else types
        matches = {
            "object": isinstance(value, dict),
            "array": isinstance(value, list),
            "string": isinstance(value, str),
            "integer": type(value) is int,
            "number": finite(value),
            "boolean": type(value) is bool,
            "null": value is None,
        }
        require(
            any(matches.get(kind, False) for kind in types), f"{location}: wrong type"
        )
    if "const" in schema:
        require(
            type(value) is type(schema["const"]) and value == schema["const"],
            f"{location}: wrong constant",
        )
    if "enum" in schema:
        require(value in schema["enum"], f"{location}: unknown enum {value!r}")
    if isinstance(value, dict):
        require(
            set(schema.get("required", [])) <= value.keys(),
            f"{location}: missing fields",
        )
        properties = schema.get("properties", {})
        for key, item in value.items():
            child = properties.get(key, schema.get("additionalProperties", True))
            require(child is not False, f"{location}: unknown field {key}")
            if isinstance(child, dict):
                validate(item, child, root, f"{location}.{key}")
    if isinstance(value, list):
        require(len(value) >= schema.get("minItems", 0), f"{location}: too few items")
        require(
            len(value) <= schema.get("maxItems", len(value)),
            f"{location}: too many items",
        )
        if schema.get("uniqueItems"):
            require(
                len({json.dumps(v, sort_keys=True) for v in value}) == len(value),
                f"{location}: duplicate items",
            )
        if "items" in schema:
            for index, item in enumerate(value):
                validate(item, schema["items"], root, f"{location}[{index}]")
    if isinstance(value, str):
        require(len(value) >= schema.get("minLength", 0), f"{location}: empty string")
        if "pattern" in schema:
            require(re.search(schema["pattern"], value), f"{location}: invalid string")
    if finite(value):
        require(value >= schema.get("minimum", value), f"{location}: below minimum")
        require(value <= schema.get("maximum", value), f"{location}: above maximum")


def load_mapping(path=DEFAULT_MAPPING, schema_path=DEFAULT_SCHEMA):
    data = read_json(path)
    validate(data, read_json(schema_path))
    symptoms = data["symptoms"]
    require(len(symptoms) == len(set(symptoms)) == 7, "expected seven unique symptoms")
    rules = data["signal_rules"]
    require({r["symptom"] for r in rules} == set(symptoms), "signal coverage mismatch")
    require(len({r["id"] for r in rules}) == len(rules), "duplicate signal ID")
    entries = data["knowledge"]
    require(len({e["wiki_id"] for e in entries}) == len(entries), "duplicate Wiki ID")
    for entry in entries:
        require(set(entry["symptoms"]) <= set(symptoms), "unknown knowledge symptom")
        require(
            entry["wiki_id"].startswith(entry["kind"] + "-"), "Wiki kind/ID mismatch"
        )
    for rule in rules:
        require(rule["symptom"] in symptoms, "unknown signal symptom")
        for selector in rule["selectors"]:
            try:
                re.compile(selector["field_pattern"])
            except re.error as exc:
                raise ValueError("invalid selector regex") from exc
        require(
            bool(rule["selectors"]) != (rule["mode"] == "external"),
            "external signals have no metric selectors",
        )
    return data
