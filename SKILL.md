---
name: ninetoothed-triton-ascend-pass-skill
description: NineToothed Ascend Pass 与调优领域规范、定向测试观测、独立审查和版本化优化映射；包含历史迁移资料的固定版本恢复入口。
---

# NineToothed Ascend 领域工具

本仓库的四大职责是九齿 Pass/调优领域规范、定向 pytest_bridge 观测、review_gate
独立审查门禁，以及 summary v2 → Wiki → 编译器实际符号的版本化优化映射。
所有路径从任务配置读取；保护已有 dirty/untracked，不自动提交、推送、安装依赖或 reset。

## 选择领域与定位

- 正确性问题使用 [新 Pass 开发](skills/ninetoothed-ascend-pass-development/SKILL.md)，
  先复现并区分 frontend/IR/pass/emitter/toolchain/runtime/测试，不预设必须增加 Pass。
- 正确性成立后使用 [性能调优](skills/ninetoothed-ascend-performance-tuning/SKILL.md)，
  冻结输入、精度、ABI、计时与回退约束，保留全部失败和未测范围。
- 使用 [独立审查](skills/ninetoothed-compiler-review/SKILL.md) 与现有 freeze/check/gate/guard，
  不另建审批逻辑。每轮 Reviewer 全新上下文，源码或证据变化后重新冻结。
- 历史迁移只读 [归档恢复说明](docs/history/legacy-migration/recovery.md) 与固定版本资料。
  旧 init/run/recover/finish 执行器已退役，不在当前活动目录恢复它们。

任务和实验交给 KDA-Ninetoothed，设备锁/健康/隔离与实际执行交给当前 ntops 执行器。
msopprof-report-skill 负责 profile 采集、summary 与比较；没有同一物理设备协议的采集
接口时记录阻塞，不另写 runner。完整边界见 [职责与外部接口](references/interfaces.md)。

## 实现与定向观测

按 opcode、类型、shape/layout、effects 和 def-use 选择最小变换，禁止算子名分派、
整算子模板、生成源码字符串修补、隐式精度降低或其他 backend fallback。
Ascend 专用重写/调度优先放私有后端；公共层变化必须证明后端无关契约缺失。
元数据必须有实际 consumer，注册 Pass 必须在真实 trace 中出现。

pytest_bridge 用于已有精确测试节点的观测，绑定 NT_PASS_TARGET、NT_PASS_BACKEND、
NT_PASS_LAYER、NT_PASS_NODE 与 NT_PASS_EVIDENCE。source-only 禁材料化与设备初始化；
设备验证需真实 handle 调用、实际 backend 与同步。bridge 不提供设备锁或调度器，
设备用例仍由已有受锁执行入口运行。源码、build、runtime 与性能结论分别记录。

## 三路映射

先按 [映射协议](references/mapping-protocol.md) 校验真实绑定，再读取 stdout JSON：

```bash
python "$NT_SKILL_ROOT/scripts/check_mapping.py" \
  --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
python "$NT_SKILL_ROOT/scripts/map_profile.py" --summary "$SUMMARY_JSON"
```

映射只提出 hypothesis，保留 task/device/launch/core、原指标行、缺失与拒绝原因。
资源限制与 Host 开销需要额外证据；不自动改为 observed，不提升 Wiki pattern 状态。
KDA 的诊断 sidecar 绑定 summary/comparison/mapping、原件与摘要；profiler Task 耗时
不进入稳态 benchmark。历史验收只在其原版本和范围内成立，不能当作当前编译器状态。
