# NineToothed Ascend Skills

面向 NineToothed Ascend 编译器开发的领域 Skills，提供 Pass 开发与调优规范、定向测试观测、独立审查门禁和版本化优化映射。

## 架构与仓库分工

| 仓库 | 职责 |
| --- | --- |
| 本仓库 | 开发与调优 Skills、pytest 观测、审查门禁、profiler → Wiki → 编译器符号映射 |
| CompilerWiki-Ascend | 可检索的编译机制、优化模式和来源证据 |
| KDA-Ninetoothed | 实验编排、环境身份、结果证据和案例导出 |

设备执行使用 ntops，profiling 采集、摘要和对比使用 msopprof-report-skill。

## 目录结构

```text
.github/workflows/         离线 CI
mappings/                  优化映射数据与 schema
references/                职责接口与映射协议
scripts/                   定向测试桥接、映射与校验工具
skills/
  ninetoothed-ascend-pass-development/
  ninetoothed-ascend-performance-tuning/
  ninetoothed-compiler-review/
tests/                     工具与跨仓契约测试
docs/history/legacy-migration/  历史迁移规则与验收档案
LICENSE
README.md
SKILL.md
pyproject.toml
requirements-dev.txt
```

## 安装与环境准备

需要 Python 3.11+ 和 Git。在本仓库根目录创建开发环境：

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
export NT_SKILL_ROOT="$PWD"
```

按实际检出位置设置外部仓库，下面假定它们位于同一父目录：

```bash
export NT_WIKI_ROOT="$(cd ../CompilerWiki-Ascend && pwd)"
export NT_NINETOOTHED_ROOT="$(cd ../ninetoothed && pwd)"
export MSOPPROF_SKILL="$(cd ../msopprof-report-skill && pwd)"
```

映射工具仅使用 Python 标准库。编译和设备实验在 KDA 配置的环境中运行。
如需作为 Codex Skills 安装，先设置 `CODEX_SKILLS_ROOT` 为目标目录，再创建链接：

```bash
mkdir -p "$CODEX_SKILLS_ROOT"
ln -s "$NT_SKILL_ROOT" "$CODEX_SKILLS_ROOT/ninetoothed-triton-ascend-pass-skill"
for name in ninetoothed-ascend-pass-development ninetoothed-ascend-performance-tuning ninetoothed-compiler-review; do
  ln -s "$NT_SKILL_ROOT/skills/$name" "$CODEX_SKILLS_ROOT/$name"
done
```

## 快速开始

从已有 profiling 摘要生成调优线索；`SUMMARY_JSON` 指向 msopprof 的 summary v2 文件：

```bash
export SUMMARY_JSON="${SUMMARY_JSON:?请设置已有 summary.json 的路径}"
python scripts/check_mapping.py \
  --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
python scripts/map_profile.py --summary "$SUMMARY_JSON"
pytest
ruff check .
```

映射命令向 stdout 输出分 task/core 的症状假设、推荐 Wiki ID 和编译器候选入口。
随后在 Wiki 检索机制，在 KDA 创建实验，并按性能 Skill 记录测量结果。
定向测试的节点选择、观测产物及审查命令见下方协议。

测试串行运行，真实 Git 门禁测试使用固定协作锁。

## GitHub Actions 配置

在 GitHub 仓库的 **Settings → Secrets and variables → Actions** 中配置：

- **Variables** 中设置 `COMPILER_WIKI_REPOSITORY`（例如 `zebra-uestc/CompilerWiki-Ascend`）和
  `COMPILER_WIKI_REVISION`（该仓的完整 40 位 commit SHA）。手动运行可通过 `wiki_repository`
  和 `wiki_revision` 输入覆盖。
- **Secrets** 中设置 `ORG_READ_TOKEN`，用于读取 CI 所需的私有依赖仓库。未提供该 Secret 时
  使用当前仓库的 `github.token`，其权限不足以读取其他私有仓库。

profiler 和编译器版本固定在 workflow 中。

## 文档与规范导航

| 入口 | 用途 |
| --- | --- |
| [根 Skill](SKILL.md) | 领域任务入口与历史迁移路线 |
| [Pass 开发](skills/ninetoothed-ascend-pass-development/SKILL.md) | 正确性诊断与编译器修复 |
| [性能调优](skills/ninetoothed-ascend-performance-tuning/SKILL.md) | 基线、profiling、调度与 Pass 优化 |
| [独立审查](skills/ninetoothed-compiler-review/SKILL.md) | freeze、check、gate 与 guard |
| [外部接口](references/interfaces.md) | 三仓及设备工具的职责与公开接口 |
| [三路映射协议](references/mapping-protocol.md) | 指标有效性、症状与符号绑定 |
| [历史迁移档案](docs/history/legacy-migration/recovery.md) | 退役流程的规则、回归清单与验收记录 |

## 许可证

[MIT](LICENSE)。
