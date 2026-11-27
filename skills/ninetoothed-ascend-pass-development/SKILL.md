---
name: ninetoothed-ascend-pass-development
description: 根据 ntops.lab 的失败在 NineToothed 0.26 上诊断 Ascend 编译问题、开发新 pass 或最小修复，并通过独立审查与回归验收。适用于新语义修复，不要求存在 0.25 对应规则；历史迁移和纯性能优化分别使用其专用 skill。
---

# Ascend 新 pass 与正确性修复

本 skill 以可复现的问题为任务单位。失败算子是调查入口，不预设必须增加 pass；合法结果包括修复现有 pass、pipeline、materializer、ntops kernel，或证明测试/工具链契约问题并明确记录。

## 工作边界

- 默认编译器 `${NT_NINETOOTHED_ROOT}`，算子库 `${NTOPS_LAB}`。先检查两仓库的分支、HEAD、暂存/未暂存修改、Untracked 文件和实际 Python 导入路径；保护已有修改。
- 读取可用的 `ninetoothed-compiler-development` 和 `compiler-pass-pipeline`；结构性修改再读共享架构规范。历史迁移 skill 只用于确实需要对照旧版本的任务，不继承其固定规则表、禁止运行 ntops 或测试文件阶段限制。
- 使用本 skill 的 [工作契约](references/development-contract.md) 定义任务、验证和独立审查交付。用户仅要求诊断或测试时，按其范围执行，不自动修改代码。
- 保留本地 tests 与提交范围的区别。用户当前不准备提交 tests，不暂存、提交、推送或清理它们；必要的测试修改仍需服从本轮任务范围。

## 开发循环

1. 从完整 ntops 结果选一个失败组，记录准确节点、输入、错误、既有基线及环境；同名算子或相似误差只是假设，不能直接判为同根因。
2. 在当前代码复现并归因到 frontend/SSA、pass、schedule、emitter、toolchain、runtime、ntops kernel 或测试。区分 source、build、runtime correctness；无法复现时保存差异并补充证据。
3. 提出最小方案和验收契约，由独立 Reviewer 检查责任层、变换前提及验证是否足够。普通实现选择自主推进；改变语义、容差或用户范围时明确交由用户决定。
4. Builder 实现最小修改。按 opcode、类型、shape/layout、effects 和 def-use 匹配；不按 kernel/变量名分派，不生成整算子模板，不用 source 文本后处理或其他 backend fallback。
5. 涉及 pass 变化时验证它实际进入 pipeline；按实际修复层保存需要的前后 IR、生成源码、pass trace 和 launch 信息；先目标案例，再相关边界和非目标核心回归。选择能证伪实现的测试，不机械扩充矩阵。
6. 按共享审查协议使用 `guard` 协调写入，保持审查输入稳定；冻结两仓库的候选身份、任务差异和执行证据，由独立 Reviewer 审查实现、证据及历史 findings。验证请求交给统一执行器；Reviewer 不修改实现、不启动独立 NPU 队列。
7. 修复或提供反证后重审受影响范围。源码变化使旧候选批准失效。只有目标验收、回归与当前候选审查均成立，才完成任务；预算耗尽或证据缺失保留未完成并报告。

## 不变量

- Ascend 私有合法性、数值重写及调度优先放其私有层。公共层修改须证明后端无关契约缺失，并审查其他后端影响；不得承诺未执行的设备后端通过。
- 不放宽容差、修改参考结果、减少节点、增加 skip/xfail 来获得通过。确有测试缺陷时单独说明并证明，不把测试修正伪装成编译器修复。
- 资源、缓存、JIT/AOT、Context 或并发改动应调用对应 runtime 审查；JIT 通过不能声称 AOT 通过。
- NPU 沿用现有设备锁、隔离标记和 ntops `NpuValidationQueue`。其逐例进程隔离队列不使用 xdist；不得换锁目录绕开隔离或自动 reset 设备。其他测试根据其能力及并发约束执行。
- 每项任务可保留历史失败，但不得新增回归或隐藏原有失败。宣称全算子通过前，在最终候选完整收集并执行所有声明节点，交代 skip、未知、待执行及设备限制。

## 审查与交付

独立审查由本仓库共享的 `ninetoothed-compiler-review` skill 执行，使用 `pass-development` profile；先解析本 skill 安装链接，再定位同级目录。缺失时明确审查尚未执行，不用 Builder 自评代替独立批准。

输出中文任务结论：根因、实际修改层、真实命令和结果、已解决/持续失败节点、审查问题处置、未测范围与候选身份。确定性完成门禁由共享执行器判定，模型 LGTM 不能替代执行结果。

## 外部职责与证据映射

执行路径和设备协议以 KDA-Ninetoothed 的 skills/nt-perf-task/SKILL.md、docs/evidence.md
和 docs/workspace.md 为准；profiling 的采集、summary v2 与比较以 msopprof-report-skill
的 helpers/README.md 为准。本 Skill 不维护设备 runner；当前执行入口与设备锁由 ntops 提供。
读取本仓库 [职责与外部接口](../../references/interfaces.md) 与
[三路映射协议](../../references/mapping-protocol.md)。

NT_SKILL_ROOT 为解析安装链接后的本仓库根目录；路径由任务配置提供。

```bash
python "$NT_SKILL_ROOT/scripts/check_mapping.py" \
  --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
python "$NT_SKILL_ROOT/scripts/map_profile.py" --summary "$SUMMARY_JSON"
```

先检查绑定，再读取 stdout JSON 的分 task/core 假设、原行证据、拒绝原因和候选修改入口。
不得把自动 hypothesis 升级成 observed；映射不证明实现、因果或收益。
资源分配与 Host 开销必须补独立证据；原始 summary 与映射/页/源码身份进入 KDA 冻结包。
