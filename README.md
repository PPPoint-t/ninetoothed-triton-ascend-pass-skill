# NineToothed Ascend 领域 Skills

本仓库维护旧规则迁移、正确性开发、性能调优、独立审查及优化知识映射。
Batch 1 保留旧迁移执行器和历史验收记录；设备执行统一接入与旧工具归档留待后续批次。

| 任务 | 入口 |
| --- | --- |
| 旧规则迁移 | [根 SKILL](SKILL.md) |
| 正确性修复 | [ninetoothed-ascend-pass-development](skills/ninetoothed-ascend-pass-development/SKILL.md) |
| 性能调优 | [ninetoothed-ascend-performance-tuning](skills/ninetoothed-ascend-performance-tuning/SKILL.md) |
| 独立审查 | [ninetoothed-compiler-review](skills/ninetoothed-compiler-review/SKILL.md) |

三个子 Skill 的名称、目录和同级定位关系保持不变。review gate 的 CLI、schema v2
候选身份和固定协作锁保持兼容。详见[职责与外部接口](references/职责与外部接口.md)。

## 路径与安装

由调用方配置 NT_SKILL_ROOT、NT_NINETOOTHED_ROOT、NT_WIKI_ROOT、NTOPS_LAB、
MSOPPROF_SKILL、NT_KDA_ROOT、NT_REVIEW_TASK 和 NT_PYTHON。
NT_SKILL_ROOT 指向解析安装链接后的本仓库根目录；外部仓库路径不得从用户名推断。

安装时先核对已有链接，不覆盖其他来源。CODEX_SKILLS_ROOT 是调用方明确选择的安装目录：

```bash
ln -s "$NT_SKILL_ROOT" "$CODEX_SKILLS_ROOT/ninetoothed-triton-ascend-pass-skill"
for name in ninetoothed-ascend-pass-development ninetoothed-ascend-performance-tuning ninetoothed-compiler-review; do
  ln -s "$NT_SKILL_ROOT/skills/$name" "$CODEX_SKILLS_ROOT/$name"
done
```

脚本需要 Python 3.11+；新增映射工具仅使用标准库。实际编译、测试和 profiling 使用调用方
已有环境，本仓库不安装依赖、不重置设备、不自动提交或推送。

## 三路映射

先用 msopprof-report-skill 解析已有采集，再使用本仓库的只读工具：

```bash
python scripts/check_mapping.py --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
python scripts/map_profile.py --summary "$SUMMARY_JSON"
```

两条命令只读输入、将 JSON 写至 stdout；退出 0 表示结构处理成功，2 表示输入或绑定错误。
map_profile 的 0 不代表发现瓶颈或任何候选获批。缺证据通过 rejected/unavailable 显式返回。
所有症状保持 hypothesis，资源分配和 Host 开销需要额外证据。

[三路映射协议](references/三路映射协议.md)说明有效性、范围和冻结方式；
[完整映射表](skills/ninetoothed-ascend-performance-tuning/references/测量契约.md#三路优化映射表)
列出九个 pattern、四个 technique 和实际符号。

## 独立门禁

```bash
NT_REVIEW_SCRIPT="$NT_SKILL_ROOT/skills/ninetoothed-compiler-review/scripts/review_gate.py"
python "$NT_REVIEW_SCRIPT" --help
python "$NT_REVIEW_SCRIPT" check --candidate "$NT_REVIEW_TASK/candidate"
python "$NT_REVIEW_SCRIPT" gate --candidate "$NT_REVIEW_TASK/candidate" \
  --review "$NT_REVIEW_TASK/review.json" --verification "$NT_REVIEW_TASK/verification.json"
```

freeze/check/gate 使用固定用户协作锁，guard 让前台子进程继承同一锁。
门禁不执行测试、不认证 Reviewer 来源，也不证明性能；完整格式见
[契约与运行协议](skills/ninetoothed-compiler-review/references/契约与运行协议.md)。

## 旧迁移执行器

scripts/workflow.py、engine.py、mdio.py、device_probe.py 和 pytest_bridge.py 仍保留。
旧命令参数名不变，但路径与物理设备必须显式给出，不再隐式选取本机目录或物理卡。
新性能任务不使用旧执行器另开设备队列。已有批次先按[恢复协议](references/编排与恢复约定.md)
检查；当前回归清单没有源码层入口，不能凭设备结果完成双 target 源码门禁。

```bash
python scripts/workflow.py init --output "$NT_PASS_BATCH" \
  --source "$NT_LEGACY_COMPILER_ROOT" --target "$NT_NINETOOTHED_ROOT" --policy "$NT_COMPILER_SKILLS_ROOT"
python scripts/workflow.py status --batch "$NT_PASS_BATCH"
```

[历史验收](验收记录.md)只记录当时版本与执行条件，不代表当前正确性或性能。

## 维护验证

在本仓库串行执行，不使用 pytest-xdist：review gate 的真实 Git 测试共享生产锁协议，
不得更换 HOME、替换锁文件或更换锁根来绕开占用。

```bash
pytest
python scripts/check_mapping.py --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
ruff check .
```

测试可从相邻的既有仓库定位 Wiki/编译器，CI 应显式设置上述两个环境变量，缺失会失败。
运行前保持实际编译器和 Wiki 只读；测试仅在临时目录构造假数据、Git 仓库及证据。
