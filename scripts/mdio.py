"""Chinese bridge observations and atomic local writes; no execution or locks."""

import html
import os
import tempfile
from pathlib import Path


def cell(value):
    return (
        html.escape(str(value), quote=False)
        .replace("|", "&#124;")
        .replace("\n", "<br>")
    )


def table(headers, rows):
    lines = ["| " + " | ".join(map(cell, headers)) + " |"]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    lines.extend("| " + " | ".join(map(cell, row)) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def read_table(path, headers):
    lines = Path(path).read_text().splitlines()
    found = []
    active = False
    for line in lines:
        if not line.startswith("| ") or not line.endswith(" |"):
            active = False
            continue
        parts = [
            html.unescape(x.strip().replace("<br>", "\n"))
            for x in line.strip("|").split("|")
        ]
        if parts == list(headers):
            if found or active:
                raise ValueError(f"重复表格：{path}")
            active = True
            continue
        if not active or all(x == "---" for x in parts):
            continue
        if len(parts) != len(headers):
            raise ValueError(f"表格列数错误：{path}")
        found.append(dict(zip(headers, parts)))
    if not found:
        raise ValueError(f"缺少表格或表格为空：{path}，列：{headers}")
    return found


def fields(path):
    result = {}
    for row in read_table(path, ("项目", "内容")):
        if row["项目"] in result:
            raise ValueError(f"重复字段：{path}：{row['项目']}")
        result[row["项目"]] = row["内容"]
    if result.get("记录格式版本") != "1":
        raise ValueError(f"不支持的记录格式：{path}")
    return result


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".写入-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_fields(path, title, values, body=""):
    values = {"记录格式版本": "1", **values}
    atomic_write(
        path, f"# {title}\n\n" + table(("项目", "内容"), values.items()) + "\n" + body
    )
