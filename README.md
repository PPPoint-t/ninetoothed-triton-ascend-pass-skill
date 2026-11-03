# NineToothed Ascend 开发与独立审查 Skills

用于在 Codex 中开展 NineToothed Triton-Ascend 后端开发：迁移 0.25 的历史规则、修复 0.26 的正确性问题、优化已经正确的工作负载，并通过独立代码审查交付结果。

日常使用方式是选择一个领域 skill，在对话中说明任务。主控 agent 负责组织实现、测试和 Reviewer；仓库中的 Python 工具负责迁移状态管理、候选冻结和完成门禁。

## 选择入口

| 你要做的事 | 使用的 skill | 输入与结果 |
| --- | --- | --- |
| 将 0.25 的旧 Ascend 规则迁入 0.26 | [ninetoothed-triton-ascend-pass-skill](SKILL.md) | 对照旧源码，逐条判断是否需要迁移，保存规则进度和算子回归 |
| 根据 ntops.lab 失败修复 0.26 | [ninetoothed-ascend-pass-development](skills/ninetoothed-ascend-pass-development/SKILL.md) | 从复现与归因开始，选择必要 pass 或最小修复，通过回归及独立审查 |
| 优化已经正确的工作负载 | [ninetoothed-ascend-performance-tuning](skills/ninetoothed-ascend-performance-tuning/SKILL.md) | 固定测量契约，比较 baseline 与候选，报告收益、波动和回退 |
| 独立检查已有方案或候选 | [ninetoothed-compiler-review](skills/ninetoothed-compiler-review/SKILL.md) | 读取契约、源码与原始证据，返回覆盖结果、问题及复核结论 |

两个新领域 skill 已接入共享审查流程，通常只需调用领域入口。旧迁移保留原有状态机和 `finish` 门禁；需要增加独立审查时，在任务中明确要求。新开发不要求 0.25 源码，也不继承旧迁移的固定规则表和测试阶段限制。

## 架构

系统分为三层：领域 skill 决定工作方法，主控 agent 安排执行与独立审查，确定性脚本校验状态和证据身份。迁移、正确性修复和性能优化都优先落在 Ascend 私有层；公共层变化需要可复现的通用契约/瓶颈依据，并审查其他后端影响。

```mermaid
flowchart TD
    U[用户任务] --> M[旧规则迁移]
    U --> D[0.26 正确性修复]
    U --> P[性能调优]
    M --> W[workflow.py：迁移批次与回归门禁]
    D --> B[主控 / Builder：归因、实现、验证]
    P --> B
    B --> R[独立 Reviewer：方案审查、源码审查、复核]
    R -->|修复或补证据| B
    B --> F[review_gate.py freeze：冻结候选与输入]
    F --> R
    R -->|最终批准| G[review_gate.py gate：核对当前候选与报告]
    G --> O[主控核对领域目标并交付]
    M -. 用户要求接入审查 .-> B
```

- **Builder** 修改代码、执行验证并保存原始证据。失败先归因到实际责任层，不预设每个问题都需要新增 pass。
- **Reviewer** 使用全新上下文，只读审查需求、候选及证据。验证请求交给主控执行，避免另开 NPU 队列；修复和反证需要复核。
- **迁移执行器** `scripts/workflow.py` 管理批次、逐例运行、回归比较与恢复。
- **审查门禁** `review_gate.py` 冻结两个仓库的工作树和索引、契约、规范与证据，拒绝过期候选和不完整报告。

Skill 是 agent 的工作指令；它需要正在运行的主控。脚本不自行启动模型，仓库没有后台审查服务或全局 Stop hook。

### 仓库结构

```text
SKILL.md                              旧迁移入口
scripts/                              迁移执行器、测试观测和设备管理
references/                           迁移规则、算子清单和恢复协议
skills/
  ninetoothed-ascend-pass-development/ 正确性开发入口与任务契约
  ninetoothed-ascend-performance-tuning/ 性能入口与测量契约
  ninetoothed-compiler-review/
    SKILL.md                          共享 Reviewer 流程
    references/                       报告格式、运行协议和领域清单
    scripts/review_gate.py             freeze / check / gate / guard
tests/                                旧迁移执行器与 bridge 自测
```

## 安装与环境

脚本运行需要 Linux 和 Python 3.11+，不需要 `pip install` 本仓库。算子验证还需要已有的 NineToothed、pytest、Torch、Triton-Ascend、torch-npu/CANN 环境及可用 NPU。只读源码审查和门禁行为测试可以不使用 NPU。

本机默认路径如下；其他机器应在任务中给出实际路径：

| 路径 | 用途 |
| --- | --- |
| `/home/swy/infini/ninetoothed` | NineToothed 0.26 目标仓库 |
| `/home/swy/infini/ntops.lab` | 新开发和性能任务的算子、参考与验证入口 |
| `/home/swy/infini/ninetoothed-swy` | 旧迁移使用的 0.25 源码，只读 |
| `/home/swy/infini/ninetoothed.skill` | 通用编译器开发、后端和 pass 规范 |

领域入口会按需读取通用规范，无需在每次任务中重复列出所有依赖 skill。安装链接不会安装编译器、工具链或硬件依赖。

在尚未安装的环境中执行以下命令；已存在的链接先核对来源，避免覆盖：

```bash
NT_SKILL_REPO=/home/swy/infini/ninetoothed-triton-ascend-pass-skill
mkdir -p ~/.codex/skills
ln -s "$NT_SKILL_REPO" ~/.codex/skills/ninetoothed-triton-ascend-pass-skill
for NT_SKILL_NAME in ninetoothed-ascend-pass-development \
  ninetoothed-ascend-performance-tuning ninetoothed-compiler-review; do
  ln -s "$NT_SKILL_REPO/skills/$NT_SKILL_NAME" "$HOME/.codex/skills/$NT_SKILL_NAME"
done
```

可用 `readlink -f ~/.codex/skills/ninetoothed-compiler-review` 检查安装目标。若当前会话未发现 skill，重开会话，或直接提供对应 `SKILL.md` 的绝对路径。领域 skill 会解析安装链接，定位同级共享审查目录，因此应保留上述目录组织。

## 使用方法

### 修复 ntops.lab 正确性失败

在 Codex 中发送：

```text
$ninetoothed-ascend-pass-development
处理 ntops.lab 中 <准确 pytest 节点> 的失败。
先复现并判断责任层，再做最小修复，完成相关回归和独立审查。
编译器：/home/swy/infini/ninetoothed
算子库：/home/swy/infini/ntops.lab
结果目录：/home/swy/infini/validation/<本任务名称>
保留已有 dirty 和 Untracked；本地测试不暂存、不提交。
```

提供节点、失败日志或已有结果目录，有助于建立可比较基线。只想诊断时写明“仅诊断，不修改代码”。主控会检查实际导入路径和源码身份，区分 frontend/SSA、pass、schedule、emitter、toolchain、runtime、kernel 或测试问题，再决定修改位置。

正确性开发的输入、验收与证据要求见 [工作契约](skills/ninetoothed-ascend-pass-development/references/工作契约.md)。真实 NPU 验证沿用 ntops 的 `NpuValidationQueue` 与设备隔离协议，逐例串行，不使用 xdist；未开启验证开关产生的 skip 不能算通过。

### 做性能优化

```text
$ninetoothed-ascend-performance-tuning
优化 <工作负载及 shape/dtype 集合>，这些节点已有正确性通过证据：<路径>。
比较当前 baseline 与候选的 <kernel 延迟或端到端时间>。
先固定收益目标、允许回退和测量预算，再实现、测量并独立审查。
结果目录：/home/swy/infini/validation/<本任务名称>
```

目标还没有定义清楚时，先要求建立基线和测量方案。可以只优化已正确的子集，但报告必须保留声明范围。编译、调优、kernel 和端到端时间分别记录；正确性队列的进程启动、排队和阻塞执行耗时不能当作 kernel 延迟。详见 [测量契约](skills/ninetoothed-ascend-performance-tuning/references/测量契约.md)。

### 继续旧 pass 迁移

```text
$ninetoothed-triton-ascend-pass-skill
从批次 <已有批次路径> 恢复，继续下一条规则。
先检查目标 tests/ 的原状覆盖，再判断旧规则是否仍需迁移。
本轮需要独立代码审查，使用 migration profile。
```

旧迁移按规则逐条工作：算子发现 → 0.26 基线 → 旧规则对照 → 最小变换 → 目标与核心回归 → 比较 → finish。完整规则见 [迁移规则表](references/迁移规则表.md)，执行边界见 [根 SKILL.md](SKILL.md)。

**当前迁移配置的限制：** [算子回归清单](references/算子回归清单.md) 没有源码层节点，`collect --layer 源码` 会拒绝；`finish` 仍要求双 target 源码核心及 Ascend 设备核心证据。目前可分析、执行已有设备验证或暂缓；进入允许的源码验证阶段并补足真实入口后，才能完成非“暂缓”规则。两个新领域流程不受该清单限制。

需要手动查看或管理批次时，在本仓库根目录运行：

```bash
# 新任务选一个不存在的目录；已有批次跳过 init。
NT_PASS_BATCH=/home/swy/infini/ninetoothed/agent/我的迁移批次
python scripts/workflow.py init --output "$NT_PASS_BATCH"
python scripts/workflow.py status --batch "$NT_PASS_BATCH"

# 恢复已有批次；recover 更新检查点，不自动重放未知设备执行。
python scripts/workflow.py recover --batch "$NT_PASS_BATCH"
```

| 命令 | 作用 |
| --- | --- |
| `begin` | 开始一条 M01—M12 规则，同一批次一次一条 |
| `collect` / `run` | 生成精确节点计划，再执行基线或修改后验证 |
| `compare` | 逐节点比较；无新增回归仍可能存在旧失败 |
| `finish` | 检查当前源码的核心与目标证据，记录完成或暂缓 |
| `status` / `recover` | 查看中文状态、核对中断与过期证据 |
| `recover-device` | 外部恢复完成后做健康检查，不 reset 设备 |

具体参数使用 `python scripts/workflow.py <命令> --help` 查看；状态、设备互斥和故障恢复要求见 [编排与恢复约定](references/编排与恢复约定.md)。

## 独立审查怎样运行

**通常不需要手动打开两个 agent。** 使用新领域 skill 时，主控在宿主支持委派的情况下，为每轮诊断、最终审查和修复后的复核分别新建全新上下文的 Reviewer，不续用上一轮审查会话。每轮传入当前候选、原始需求与证据，以及完整历史问题和处置记录；新上下文不会清空问题历史。审查包括实现前的 `diagnosis` 和验证后的 `final`；诊断意见不能代替最终批准。

```text
约定目标与预算 → 诊断审查 → 实现与验证 → 冻结候选
→ 独立最终审查 → 修复或反证 → 新候选与复核 → gate → 交付
```

主控在预算内持续组织上述循环，无需用户每轮手动催促；所有阻塞问题经复核关闭、当前候选验收与领域验证及 gate 均通过后完成，非阻塞后续事项明确列出。审查通过不代表代码绝无问题。默认预算是三个不同源码候选、五次 Reviewer 调用，包含诊断、复核和失败重试；可在任务开始时调整。预算和历史问题由主控维护。预算用尽、输入缺失或独立审查失败时保留未完成状态。

若宿主无法委派，或 Reviewer 没有成功读到任务，可以手动新开独立会话：

```text
$ninetoothed-compiler-review
读取任务文件 <绝对路径>，按其中的 profile 和 checkpoint 独立审查。
先确认任务目标及候选身份；只读源码和证据，将报告写到指定的候选外目录。
```

把报告路径交回主控，由主控组织验证请求、修复复核及最终 gate。Reviewer 不接收 Builder 的整段对话，不修改生产代码；相同模型也可以承担 Reviewer。仅有子 agent 开关或成功创建会话，还不能说明它已经收到任务并完成审查。

### 脚本负责什么

| 工具 | 强制检查的内容 |
| --- | --- |
| `freeze` | 工作树与索引分别保存，包含非 ignored Untracked、非 Python 文件、删除状态及执行位；绑定契约、规范和证据 |
| `check` | 原仓库、输入及冻结副本与候选身份是否一致 |
| `gate` | 当前候选绑定、final/profile、验收与检查项、冻结证据引用、问题处置及报告稳定性 |
| `guard` | 用同一协作锁执行前台写入命令，协调 Builder 与门禁 |

`check`/`gate` 失败返回非零；源码、索引、契约、规范或证据改变后，需要重新冻结并复核。`gate` 成功也需要主控核对领域目标：脚本不会启动测试或模型，不认证 Reviewer 来源，也不能证明证据支持结论或代码语义正确。协作锁只约束接入协议的进程，不能阻止直接编辑器或任意绕锁写入。

报告 JSON、冻结命令、锁的用法及交接要求统一维护在 [契约与运行协议](skills/ninetoothed-compiler-review/references/契约与运行协议.md)。需要手动调用时：

```bash
NT_REVIEW_SCRIPT=/home/swy/infini/ninetoothed-triton-ascend-pass-skill/skills/ninetoothed-compiler-review/scripts/review_gate.py
python "$NT_REVIEW_SCRIPT" --help
python "$NT_REVIEW_SCRIPT" check --candidate /绝对路径/任务目录/candidate-1
python "$NT_REVIEW_SCRIPT" gate --candidate /绝对路径/任务目录/candidate-1 \
  --review /绝对路径/任务目录/review-1.json \
  --verification /绝对路径/任务目录/verification-1.json
```

## 查看结果与继续任务

新开发、性能和共享审查的任务目录放生产仓库外。主控交付时应提供中文报告和以下材料的位置：

| 材料 | 你可以确认什么 |
| --- | --- |
| 中文任务记录与契约 | 目标范围、已知失败、预算、当前结论及下一步 |
| 原始日志、IR/source、测量样本 | 实际运行的命令和结果，区分源码、build 与 runtime |
| `candidate-*/candidate.json` | 审查绑定的源码与输入身份；候选内不写报告或临时文件 |
| 独立会话记录、`review-*.json` | Reviewer 是否实际审查，问题如何关闭或保留 |
| `verification-*.json` 与 gate 输出 | 当前候选的验证覆盖及结构门禁结果 |

旧迁移批次默认在目标仓库 `agent/` 下，先看 `执行总览.md`，再看 `规则记录/`、`执行记录/`、`回归记录/` 和 `恢复检查点.md`。继续任务时将原任务目录或批次路径交给主控；代码、测试或环境已变化的证据需要重新验证。

所有流程保留已有 dirty 和 Untracked。审查证据范围与 Git 提交范围分开：本地 tests 可以入候选，不代表允许暂存或提交。失败、skip、设备阻塞和未测范围应在报告中分别列出。

NPU 超时、507014、执行进程信号或健康检查失败后，沿用现有设备锁和隔离标记。先保存日志并完成外部恢复，再按执行协议健康检查；不能靠重启 pytest、删除标记或更换锁目录继续运行。

## 维护与验证

修改 skill 后，在本仓库运行以下检查。需要已有 pytest-xdist 和 Ruff；不会自动安装依赖。

```bash
NT_SKILL_CHECK_DIR=$(mktemp -d /tmp/ninetoothed-skill-check.XXXXXXXX) || exit 1
PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -n 16 -q -p no:cacheprovider \
  --basetemp "$NT_SKILL_CHECK_DIR/pytest" || exit 1
ruff check --no-cache scripts tests skills || exit 1
ruff format --check --no-cache scripts tests skills || exit 1
for NT_SKILL_DIR in . skills/ninetoothed-ascend-pass-development \
  skills/ninetoothed-ascend-performance-tuning skills/ninetoothed-compiler-review; do
  PYTHONDONTWRITEBYTECODE=1 python -B \
    /home/swy/.codex/skills/.system/skill-creator/scripts/quick_validate.py "$NT_SKILL_DIR" || exit 1
done
git --no-optional-locks diff --check || exit 1
git --no-optional-locks diff --cached --check || exit 1
```

`tests/` 覆盖旧执行器和 bridge；Skill 格式检查也不证明行为正确。修改 `review_gate.py` 后，还需在仓库外用真实临时 Git 仓库验证有效候选、过期检测、索引与工作树差异、快照篡改、无效报告和锁竞争，保存命令与原始结果。本地行为测试不要求提交到项目 tests，也不计为编译器算子通过。

历史执行器验收见 [验收记录](验收记录.md)。当前任务的审查、正确性与性能结论，以对应任务目录中的实际证据为准。
