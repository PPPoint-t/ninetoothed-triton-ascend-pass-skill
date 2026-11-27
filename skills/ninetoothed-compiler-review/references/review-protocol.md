# 契约、候选与执行协议

## 任务记录

在生产仓库外建立唯一任务目录。中文 Markdown 为主记录；机器输入与结果用 JSON。记录目标、初始工作树、确切复现、责任层、非目标范围、候选编号、预算消耗、历史 findings、每次命令/返回码、未测层及最终结论。

`contract.json` 至少为：

```json
{
  "profile": "pass-development",
  "objective": "修复已复现的语义路径并保持相关回归",
  "acceptance": ["target-correct", "generic-transform", "no-regression"],
  "required_checks": ["target-runtime", "related-regression", "compiler-checks"]
}
```

编号之外的具体输入规格、语义不变量、预定节点集合、已知失败、能力缺口、源码归属、禁止的放宽和预算写在中文契约中，并用 `--policy` 冻结。任务约定的环境清单和原始日志用 `--evidence` 冻结。不得根据候选结果删验收项、减节点、放阈值；需求变化要记录来源并重新建立可比基线。

## 写入互斥与输入稳定

主控从执行身份确认、验证、冻结、独立审查到 gate 及交付期间保持候选、源码、索引、契约、规范、证据和报告稳定。需要改代码、补日志或改报告时，先结束使用旧候选的这一轮，再写入、冻结和复核；不要让另一个 Builder 同时修改这些输入。

Linux CLI 的 freeze/check/gate 在操作、结果判定及成功输出刷新期间持有同一个排他协作锁：`~/.cache/ninetoothed-compiler-review/workflow.lock`。同一用户的各任务共用固定锁路径，不按 task 或仓库分叉；不同任务也会保守串行。锁忙立即退出 2，不执行操作。禁止删除、替换锁文件或更换 HOME/锁根绕开占用；锁只关闭文件描述符，文件本身持久保留。它不触碰生产仓库或 Git 索引，与 NPU 的物理设备锁职责独立。

Builder 通过同一工具的 `guard` 包装实际前台写入命令（包括源码/索引、契约、日志和报告的写入）：

```bash
python "$NT_REVIEW_SCRIPT" guard -- python "$NT_REVIEW_TASK/apply-fix.py"
```

这里的 apply-fix.py 是本任务在仓库外准备的真实写入脚本，不是工具内置修复器。参数直接作为 argv 执行，不经 shell；必要时显式选择受控脚本。guard 返回子命令退出码；被信号终止时返回 128+信号编号。子进程继承锁描述符，守护主进程退出不代表写入结束；不要启动脱离该前台进程树的后台写入者。freeze/check/gate 已自带锁，不再包 guard，也不递归调用本工具，否则会因占用而拒绝。

若宿主编辑工具不能在持锁命令内使用，主控必须先停止共享这些输入的其它 Builder 和门禁，再在独占维护窗口编辑；这段操作没有脚本锁保护，不能与 gate 重叠。未接入 guard 的旧迁移执行器也适用这一规则。独立 Reviewer 保持只读；其报告由前台命令通过 guard 写到候选外。

gate 在校验报告后再次校验完整候选及报告身份，用于拒绝检查过程中持续留下的变化。协作锁保证遵守该协议的写入者不会与门禁重叠；它不阻止直接编辑器或同权限进程绕锁。重复校验只能缩短未受协调写入的窗口，不能提供任意并发写入下的原子性，也不监视命令返回后的变化。主控完成记录应绑定 candidate_id；交付前若输入已变，必须重新 gate，不能沿用返回过的 0。Python 内部函数不自动取得 CLI 锁，集成应调用 CLI 或 main，不把直接 import 后调用当作受锁协议。

## 执行顺序

先记录源码身份，执行领域要求的验证，结束后确认源码未变，再 freeze。工具本身不运行 pytest、不解析 NPU ledger、不启动模型。验证记录由执行器结果整理，不能只根据 Builder 总结填 `passed`。

下面为现有可运行接口，路径变量由使用者按真实任务设置。`NT_REVIEW_SKILL` 指向解析安装链接后的本 skill 根目录，`NT_REVIEW_SCRIPT` 指向该根目录下的 `scripts/review_gate.py`；`NT_REVIEW_TASK` 是生产仓库外的任务目录。

```bash
python "$NT_REVIEW_SCRIPT" freeze \
  --output "$NT_REVIEW_TASK/candidate-1" \
  --repo "compiler=${NT_NINETOOTHED_ROOT}" \
  --repo "ntops=${NTOPS_LAB}" \
  --contract "$NT_REVIEW_TASK/contract.json" \
  --evidence "$NT_REVIEW_TASK/validation-summary.json" \
  --evidence "$NT_REVIEW_TASK/raw-worker.log" \
  --policy "$NT_REVIEW_TASK/中文契约.md" \
  --policy "$NT_REVIEW_SKILL/SKILL.md" \
  --policy "$NT_REVIEW_SKILL/references/review-protocol.md" \
  --policy "$NT_REVIEW_SKILL/references/domain-checklist.md" \
  --policy "$NT_REVIEW_SCRIPT"
```

所有实际读取的领域 skill、规范、执行脚本和引用的独立日志也要逐个追加为 policy/evidence。摘要中仅有一个外部路径不冻结其内容；必须显式附上关键原件。记录版本、CANN/Triton 来源和设备能力，执行和门禁前核对环境；本工具不自动探测环境变化。

工具分别冻结每个仓库的工作树和索引内容，并记录 HEAD、索引摘要及 Git 状态，不限 Python。索引独有内容必须看 `index-trees/` 和 `*.index.diff`，不能只看工作树或相对 HEAD 的综合 diff。已删除文件通过候选文件集合及 Git 状态体现。tracked 的 ignored 文件仍收集；额外 ignored 输入须显式附作 evidence/policy。拒绝索引中的符号链接、子模块（包括目录不存在的 gitlink）、未合并索引及 skip-worktree/稀疏输入；非 ignored 的特殊文件（包括 FIFO/socket）也明确拒绝。ignored 且未跟踪的路径不属于源码候选，必要输入需显式附上。所有 Git 调用关闭可选索引写入，不刷新索引缓存，不要求工作树洁净。生成日志、pycache 应按项目既有 ignore 或放仓库外管理，不用清除用户文件解决过期问题。

工作树快照存 `trees/compiler/`、`trees/ntops/`，索引快照存 `index-trees/<仓库名>/`，另有综合 diff、索引 diff 与编号输入副本；`candidate.json` 提供原始路径映射和 `candidate_id`。diff 仅作导航，Reviewer 必须看树内容，Untracked 不保证出现在 diff 中。freeze 失败留下的目录不可复用。候选 schema 为 2；旧 schema 1 需重新冻结，不复用旧批准。候选目录严格检查文件和目录集合，包括空目录；禁止添加日志、报告或 pycache 到候选内，Reviewer 输出须放候选外。全部副本要求普通文件且父路径无符号链接，检查内容和执行位。快照是字节副本，不是可执行 checkout；编译导入和设备验证仍在已经记录身份的原始工作区执行。

## 独立委派与交接确认

主控为每轮创建新的 Reviewer agent/进程，使用全新上下文，不通过恢复、续聊或整段历史继承复用上一轮 Reviewer。每轮有独立的任务文件、调用记录及报告路径；记录本轮编号与候选/调用预算消耗。把 candidate 路径、candidate_id、原始需求、profile、当前 checkpoint、全部历史 findings、作者处置/反证及原始证据、适用规范路径写入候选外的任务文件，交给本轮 Reviewer。给出绝对路径与实际可读的文件，不依赖 Builder 对话或宿主隐式转发的正文。诊断阶段尚未冻结候选时，明确记录 checkpoint=diagnosis 和当前源码身份，不伪造最终 candidate_id。

Reviewer 开始实质审查前确认已读任务，回述目标、profile/checkpoint，以及 final 阶段实际从 candidate.json 读到的 candidate_id。主控核对确认与任务文件一致，并保留任务文件及独立会话原始输出。空任务、无法读取输入、候选编号不一致或模型无效输出均计为未完成调用，不能当作“没有 findings”；传输重试仍占既定 Reviewer 预算。任务正文投递失败时可以通过明确文件路径重新交接；仍不可用时使用已获授权的外部独立模型执行器，或保留审查未完成，不用 Builder 自评补位。

同轮可用当前 Reviewer 会话澄清问题或接收验证请求。Reviewer 要求修复或补证据后，结束旧轮，由 Builder 执行修改/验证，再冻结新候选并创建新 Reviewer；不能在原会话中追加“已修好”来取得新候选批准。新 Reviewer 应先独立核查当前候选，再逐项复核历史问题及新改动影响；仅针对改动影响扩大核查范围，不机械重复无关硬件测试。交接确认、每轮新上下文、预算和会话核对由活跃主控执行，review_gate.py 不验证这些步骤，也不认证 Reviewer 来源。确认读到任务只能证明交接内容可核对，不能证明审查结论正确。Reviewer 输出写到候选外；主控通过 guard 保存报告。最终审查至少输出下述 JSON，另外保存中文解释与独立会话原始输出。该协议不限定委派 API/供应商；不能虚构已调用。

```json
{
  "schema": 1,
  "candidate_id": "从candidate.json读取的真实标识",
  "profile": "pass-development",
  "checkpoint": "final",
  "reviewer_session": "真实独立会话或调用记录路径",
  "verdict": "approve",
  "coverage": [
    {"id": "target-correct", "status": "passed", "evidence": ["evidence-0"]},
    {"id": "generic-transform", "status": "passed", "evidence": ["evidence-0"]},
    {"id": "no-regression", "status": "passed", "evidence": ["evidence-0"]}
  ],
  "findings": []
}
```

拒绝或需要验证时 verdict 用 `changes_requested` / `needs_evidence`，coverage 如实标 failed / unknown；不得为了符合通过格式改事实。diagnosis checkpoint 可以给出同样结构的诊断报告，checkpoint=`diagnosis`；它不能代替 final。无生产改动的任务也要检查诊断与结论，不能凭空制造 pass。

finding 处置条目：

```json
{
  "id": "R001",
  "location": "src/path.py:123",
  "claim": "具体缺陷或契约缺口",
  "trigger": "触发所需状态/输入",
  "blocking": true,
  "disposition": "fixed",
  "reason": "复核修复或反证的结论",
  "evidence": ["evidence-0", "evidence-1"]
}
```

未解决问题用 `open`（gate 拒绝）；关闭用 `fixed` / `rejected`，非阻塞后续用 `followup` 且 blocking=false。旧问题不可从后续报告消失；变更匹配位置可更新，保留稳定编号及历史证据。严重性不等于是否阻塞本轮，发现既有问题也要注明归属，不能错误归因本轮。

主控保存 `verification.json`，其 checks 必须完整且唯一对应契约 required_checks：

```json
{
  "schema": 1,
  "candidate_id": "与review一致",
  "checks": [
    {"id": "target-runtime", "status": "passed", "evidence": ["evidence-0", "evidence-1"]},
    {"id": "related-regression", "status": "passed", "evidence": ["evidence-0"]},
    {"id": "compiler-checks", "status": "passed", "evidence": ["evidence-0"]}
  ]
}
```

有基线旧失败时 `related-regression` 的语义可定义为“精确节点对照无新增回归”，须在契约和证据中明确旧失败，不能将对应原始测试标通过。

```bash
python "$NT_REVIEW_SCRIPT" check --candidate "$NT_REVIEW_TASK/candidate-1"
python "$NT_REVIEW_SCRIPT" gate \
  --candidate "$NT_REVIEW_TASK/candidate-1" \
  --review "$NT_REVIEW_TASK/review-1.json" \
  --verification "$NT_REVIEW_TASK/verification-1.json"
```

成功退出 0；损坏、过期、缺失或未通过退出 2 并显示“未完成”。gate 不写完成状态；活跃主控检查门禁后写中文交付记录。它校验结构和证据身份，不能代替语义检查、模型来源认证或硬件验证。

预算和历史 findings 由活跃主控按本协议维护，脚本不持久记账、不检查上一轮报告是否丢失 finding。`reviewer_session` 仅校验非空标识，不认证调用来源；必须在候选外保留真实独立调用记录。严格字段校验也不能证明关闭理由正确或证据真的支持结论。

## 可移植路径与工具测试

所有示例路径由任务配置传入；不在仓库记录机器用户名或默认物理卡。Batch 1 保持
review_gate.py 实现、CLI 和候选算法不变。tests/test_review_gate.py 使用真实临时 Git
工作树、当前固定协作锁与串行 pytest；不改变 HOME，不删除或替换锁文件。
合成测试的 reviewer_session 明确为 synthetic-test-session，不能当作实际独立批准。
本仓库的工具变更也由独立 Reviewer 检查；其报告与会话记录保存在候选外。
