"""Freeze local review inputs and reject stale or incomplete approvals (stdlib only)."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path


class ReviewError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise ReviewError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(value):
    return digest(canonical(value).encode())


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"重复 JSON 字段：{key}")
            result[key] = value
        return result

    return json.loads(Path(path).read_text(), object_pairs_hook=unique)


def git(root, *args, input_data=None):
    result = subprocess.run(
        [
            "git",
            "--no-optional-locks",
            "--no-replace-objects",
            "-c",
            "diff.autoRefreshIndex=false",
            "-C",
            str(root),
            *args,
        ],
        input=input_data,
        capture_output=True,
        timeout=30,
    )
    require(result.returncode == 0, f"Git 检查失败：{root}：{result.stderr!r}")
    return result.stdout


def file_info(path):
    require(
        not any(p.is_symlink() for p in (path, *path.parents)),
        f"输入路径不能包含符号链接：{path}",
    )
    mode = path.lstat().st_mode
    require(stat.S_ISREG(mode), f"只支持普通文件，请先明确处理符号链接/子模块：{path}")
    return {"sha256": digest(path.read_bytes()), "executable": bool(mode & 0o111)}


def regular_path(path):
    require(
        not any(p.is_symlink() for p in (path, *path.parents)),
        f"路径不能包含符号链接：{path}",
    )
    return path


@contextmanager
def workflow_lock():
    # One stable inode for this user's cooperating readers and writers. Never
    # unlink the lock: replacing it would let two processes own different locks.
    path = regular_path(
        Path.home() / ".cache" / "ninetoothed-compiler-review" / "workflow.lock"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode), "审查协作锁必须是普通文件")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ReviewError(
                "审查协作锁已占用；本次未执行，请在写入/门禁结束后重试"
            ) from exc
        # Close rather than explicitly unlock: a surviving guarded child must
        # retain the lock until its foreground work actually exits.
        yield fd
    finally:
        os.close(fd)


def reject_special_files(root):
    # Git does not enumerate FIFOs/sockets as untracked. Inspect their types
    # without opening them; ignored entries remain outside the candidate.
    special = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        if Path(directory) == root:
            dirs[:] = [name for name in dirs if name != ".git"]
        for name in dirs + files:
            path = Path(directory) / name
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                special.append(os.fsencode(str(path.relative_to(root))))
    if special:
        result = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "-C",
                str(root),
                "check-ignore",
                "--no-index",
                "-z",
                "--stdin",
            ],
            input=b"\0".join(special) + b"\0",
            capture_output=True,
            timeout=30,
        )
        require(result.returncode in (0, 1), "无法检查特殊文件的 ignore 范围")
        ignored = set(result.stdout.split(b"\0"))
        require(
            all(name in ignored for name in special),
            "仓库含不支持的符号链接/FIFO/socket 等输入，请先明确审查范围",
        )


def index_state(root):
    raw_index = git(root, "ls-files", "--stage", "-z")
    entries = {}
    for entry in raw_index.split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        mode, oid, stage = metadata.decode("ascii").split()
        require(stage == "0", "不支持尚未合并的索引")
        require(mode in {"100644", "100755"}, "不支持索引中的符号链接或子模块")
        entries[os.fsdecode(raw_name)] = {"mode": mode, "oid": oid}
    flags = git(root, "ls-files", "-v", "-z")
    require(
        all(not entry or entry[:1].upper() != b"S" for entry in flags.split(b"\0")),
        "不支持 skip-worktree/稀疏输入；请先明确审查范围",
    )
    return raw_index, entries, flags


def index_blobs(root, entries):
    oids = sorted({entry["oid"] for entry in entries.values()})
    if not oids:
        return {}
    data = git(
        root, "cat-file", "--batch", input_data=("\n".join(oids) + "\n").encode()
    )
    blobs, offset = {}, 0
    for oid in oids:
        end = data.index(b"\n", offset)
        actual_oid, kind, length = data[offset:end].decode("ascii").split()
        require(actual_oid == oid and kind == "blob", "索引对象必须是 blob")
        offset = end + 1
        size = int(length)
        blobs[oid] = data[offset : offset + size]
        require(
            len(blobs[oid]) == size
            and data[offset + size : offset + size + 1] == b"\n",
            "索引对象读取不完整",
        )
        header = f"blob {size}\0".encode()
        algorithm = "sha1" if len(oid) == 40 else "sha256"
        require(
            hashlib.new(algorithm, header + blobs[oid]).hexdigest() == oid,
            "索引 blob 内容与 Git OID 不一致",
        )
        offset += size + 1
    return blobs


def repo_state(root):
    root = regular_path(root.absolute()).resolve()
    require(
        git(root, "rev-parse", "--show-toplevel").decode().strip() == str(root),
        f"需要仓库根目录：{root}",
    )
    raw_index, entries, flags = index_state(root)
    blobs = index_blobs(root, entries)
    for entry in entries.values():
        entry["sha256"] = digest(blobs[entry["oid"]])
    reject_special_files(root)
    names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    files = {}
    for raw in sorted(set(names.split(b"\0")) - {b""}):
        relative = os.fsdecode(raw)
        path = regular_path(root / relative)
        if path.exists():
            files[relative] = file_info(path)
    return {
        "root": str(root),
        "head": git(root, "rev-parse", "HEAD").decode().strip(),
        "index_sha256": digest(raw_index),
        "index_flags_sha256": digest(flags),
        "index_entries": entries,
        "status": os.fsdecode(
            git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
        ),
        "files": files,
    }


def write_snapshot(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o555 if executable else 0o444)


def snapshot_layout(manifest):
    files = {"candidate.json"}
    directories = {"trees", "index-trees"}
    for name, state in manifest["repos"].items():
        for prefix, paths in (
            ("trees", state["files"]),
            ("index-trees", state["index_entries"]),
        ):
            directories.add(f"{prefix}/{name}")
            files.update(f"{prefix}/{name}/{relative}" for relative in paths)
        files.update((f"{name}.diff", f"{name}.index.diff"))
    files.update(f"{key}.input" for key in manifest["inputs"])
    for name in files:
        directories.update(
            str(parent) for parent in Path(name).parents if str(parent) != "."
        )
    return files, directories


def check_layout(output, manifest):
    expected_files, expected_dirs = snapshot_layout(manifest)
    files, directories = set(), set()
    for path in output.rglob("*"):
        regular_path(path)
        relative = str(path.relative_to(output))
        if path.is_dir():
            directories.add(relative)
        else:
            file_info(path)
            files.add(relative)
    require(
        files == expected_files and directories == expected_dirs,
        "冻结候选文件/目录集合变化",
    )


def contract_info(path):
    contract = read_json(path)
    require(isinstance(contract, dict), "契约必须是 JSON 对象")
    require(
        contract.get("profile") in {"pass-development", "performance", "migration"},
        "未知审查 profile",
    )
    require(
        isinstance(contract.get("objective"), str) and contract["objective"].strip(),
        "缺少本轮目标",
    )
    for key in ("acceptance", "required_checks"):
        values = contract.get(key)
        require(isinstance(values, list) and values, f"契约缺少 {key}")
        require(
            all(isinstance(v, str) and v.strip() for v in values),
            f"{key} 必须是非空字符串列表",
        )
        require(len(set(values)) == len(values), f"{key} 不能重复")
    return contract


def freeze(output, repos, contract, evidence, policies):
    output = regular_path(output.absolute()).resolve()
    require(not output.exists(), "候选目录已存在；不能覆盖旧证据")
    roots = {
        name: regular_path(path.absolute()).resolve() for name, path in repos.items()
    }
    require(
        all(not output.is_relative_to(root) for root in roots.values()),
        "候选输出必须位于被审查仓库之外",
    )
    file_info(contract.absolute())
    contract_info(contract)
    states = {name: repo_state(root) for name, root in roots.items()}
    inputs = {"contract": contract.absolute()}
    inputs.update({f"evidence-{i}": p.absolute() for i, p in enumerate(evidence)})
    inputs.update({f"policy-{i}": p.absolute() for i, p in enumerate(policies)})
    require(evidence and policies, "必须提供执行证据和审查规范文件")
    require(
        all(not p.is_relative_to(output) for p in inputs.values()),
        "输入不能位于候选输出目录内",
    )
    manifest = {
        "schema": 2,
        "repos": states,
        "inputs": {key: {"path": str(p), **file_info(p)} for key, p in inputs.items()},
        "patches": {},
    }
    output.mkdir(parents=True)
    (output / "trees").mkdir()
    (output / "index-trees").mkdir()
    for name, state in states.items():
        (output / "trees" / name).mkdir()
        (output / "index-trees" / name).mkdir()
        root = Path(state["root"])
        for relative, info in state["files"].items():
            target = output / "trees" / name / relative
            data = (root / relative).read_bytes()
            require(digest(data) == info["sha256"], f"快照期间源码变化：{relative}")
            write_snapshot(target, data, info["executable"])
        blobs = index_blobs(root, state["index_entries"])
        for relative, entry in state["index_entries"].items():
            require(
                digest(blobs[entry["oid"]]) == entry["sha256"], "快照期间索引对象变化"
            )
            write_snapshot(
                output / "index-trees" / name / relative,
                blobs[entry["oid"]],
                entry["mode"] == "100755",
            )
        for filename, args in (
            (f"{name}.diff", ()),
            (f"{name}.index.diff", ("--cached",)),
        ):
            patch = git(
                root,
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--binary",
                *args,
                "HEAD",
            )
            write_snapshot(output / filename, patch)
            manifest["patches"][filename] = file_info(output / filename)
    for key, path in inputs.items():
        data = path.read_bytes()
        require(
            digest(data) == manifest["inputs"][key]["sha256"],
            f"快照期间输入变化：{path}",
        )
        write_snapshot(
            output / f"{key}.input", data, manifest["inputs"][key]["executable"]
        )
    require(
        states == {name: repo_state(root) for name, root in roots.items()},
        "快照期间仓库变化；保留失败候选，使用新输出重试",
    )
    manifest["candidate_id"] = identity(manifest)
    write_snapshot(output / "candidate.json", (canonical(manifest) + "\n").encode())
    check(output)
    return manifest["candidate_id"]


def check(output):
    output = regular_path(output.absolute()).resolve()
    require(not file_info(output / "candidate.json")["executable"], "候选清单不可执行")
    manifest = read_json(output / "candidate.json")
    candidate_id = manifest.pop("candidate_id")
    require(
        manifest.get("schema") == 2 and identity(manifest) == candidate_id,
        "候选清单损坏",
    )
    check_layout(output, manifest)
    for name, state in manifest["repos"].items():
        root = Path(state["root"])
        require(repo_state(root) == state, f"候选已过期：{name}")
        for relative, info in state["files"].items():
            require(
                file_info(output / "trees" / name / relative) == info,
                f"冻结源码损坏：{name}/{relative}",
            )
        for relative, entry in state["index_entries"].items():
            require(
                file_info(output / "index-trees" / name / relative)
                == {
                    "sha256": entry["sha256"],
                    "executable": entry["mode"] == "100755",
                },
                f"冻结索引源码损坏：{name}/{relative}",
            )
    for filename, info in manifest["patches"].items():
        require(file_info(output / filename) == info, f"冻结补丁损坏：{filename}")
    for key, info in manifest["inputs"].items():
        require(
            file_info(Path(info["path"]))
            == {k: info[k] for k in ("sha256", "executable")},
            f"输入已变化：{info['path']}",
        )
        require(
            file_info(output / f"{key}.input")
            == {k: info[k] for k in ("sha256", "executable")},
            f"冻结输入损坏：{key}",
        )
    manifest["candidate_id"] = candidate_id
    return manifest


def evidence_refs(value, evidence):
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(v, str) and v in evidence for v in value)
    )


def gate(output, review_path, verification_path):
    manifest = check(output)
    reports = {p: file_info(p) for p in (review_path, verification_path)}
    review, verification = read_json(review_path), read_json(verification_path)
    contract = contract_info(output / "contract.input")
    evidence = {k for k in manifest["inputs"] if k.startswith("evidence-")}
    for label, record in (("审查", review), ("验证", verification)):
        require(
            isinstance(record, dict)
            and record.get("candidate_id") == manifest["candidate_id"],
            f"{label}未绑定当前候选",
        )
    require(
        review.get("schema") == 1 and verification.get("schema") == 1,
        "不支持的审查/验证格式",
    )
    require(
        review.get("profile") == contract["profile"]
        and review.get("checkpoint") == "final",
        "需要正确 profile 的最终审查",
    )
    require(review.get("verdict") == "approve", "独立审查未通过")
    require(
        isinstance(review.get("reviewer_session"), str)
        and review["reviewer_session"].strip(),
        "缺少独立 reviewer 会话记录",
    )
    for key, expected, rows in (
        ("验收", contract["acceptance"], review.get("coverage")),
        ("检查", contract["required_checks"], verification.get("checks")),
    ):
        require(
            isinstance(rows, list) and all(isinstance(r, dict) for r in rows),
            f"缺少{key}结果",
        )
        require(all(isinstance(r.get("id"), str) for r in rows), f"{key}编号错误")
        require(
            sorted(r["id"] for r in rows) == sorted(expected),
            f"{key}集合不匹配或存在重复",
        )
        for row in rows:
            require(
                row.get("status") == "passed"
                and evidence_refs(row.get("evidence"), evidence),
                f"{key}未通过或缺少冻结证据：{row['id']}",
            )
    findings = review.get("findings")
    require(isinstance(findings, list), "缺少 findings，空列表须显式提供")
    ids = set()
    for finding in findings:
        require(isinstance(finding, dict), "finding 必须是对象")
        fid = finding.get("id")
        require(
            isinstance(fid, str) and fid.strip() and fid not in ids,
            "finding 编号缺失或重复",
        )
        ids.add(fid)
        for key in ("location", "claim", "trigger"):
            require(
                isinstance(finding.get(key), str) and finding[key].strip(),
                f"问题缺少 {key}：{fid}",
            )
        require(
            type(finding.get("blocking")) is bool, f"问题缺少 blocking 布尔值：{fid}"
        )
        require(
            finding.get("disposition") in {"fixed", "rejected", "followup"},
            f"问题尚未解决：{fid}",
        )
        require(
            isinstance(finding.get("reason"), str) and finding["reason"].strip(),
            f"问题处置缺少理由：{fid}",
        )
        require(
            evidence_refs(finding.get("evidence"), evidence),
            f"问题处置缺少冻结证据：{fid}",
        )
        if finding["disposition"] == "followup":
            require(finding.get("blocking") is False, f"阻塞问题不能排入后续：{fid}")
    require(check(output) == manifest, "门禁期间候选身份变化")
    require(
        all(file_info(p) == info for p, info in reports.items()),
        "门禁期间审查或验证报告变化",
    )
    return manifest["candidate_id"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("freeze")
    create.add_argument("--output", type=Path, required=True)
    create.add_argument(
        "--repo", action="append", required=True, help="name=/absolute/repo"
    )
    create.add_argument("--contract", type=Path, required=True)
    create.add_argument("--evidence", type=Path, action="append", required=True)
    create.add_argument("--policy", type=Path, action="append", required=True)
    for command in ("check", "gate"):
        p = sub.add_parser(command)
        p.add_argument("--candidate", type=Path, required=True)
        if command == "gate":
            p.add_argument("--review", type=Path, required=True)
            p.add_argument("--verification", type=Path, required=True)
    guarded = sub.add_parser(
        "guard", help="持有同一协作锁执行前台写入命令（不使用 shell）"
    )
    guarded.add_argument("argv", nargs=argparse.REMAINDER, help="-- command [args...]")
    args = parser.parse_args(argv)
    try:
        with workflow_lock() as lock_fd:
            result = dispatch(args, lock_fd)
            # Pipe/file stdout is buffered; publish the result before releasing
            # the lock, and let flush failures take the nonzero error path.
            sys.stdout.flush()
            return result
    except (
        ReviewError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"未完成：{exc}", file=sys.stderr)
        return 2


def dispatch(args, lock_fd):
    if args.command == "guard":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        require(command, "guard 缺少前台命令：guard -- command [args...]")
        result = subprocess.run(command, pass_fds=(lock_fd,))
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    else:
        if args.command == "freeze":
            repos = {}
            for entry in args.repo:
                name, path = entry.split("=", 1)
                require(
                    re.fullmatch(r"[a-z][a-z0-9-]*", name) and name not in repos,
                    "仓库名称非法或重复",
                )
                repos[name] = Path(path)
            print(freeze(args.output, repos, args.contract, args.evidence, args.policy))
        elif args.command == "check":
            print(check(args.candidate)["candidate_id"])
        else:
            print(
                "审查与验证门禁通过："
                + gate(args.candidate, args.review, args.verification)
            )
        return 0


if __name__ == "__main__":
    sys.exit(main())
