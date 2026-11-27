# 按任务选择审查重点

只读取当前 profile。共通检查：先独立查看契约、候选和原始结果，再对照作者陈述；沿调用链查适用前提，允许依赖特定输入、状态或并发的真实问题。每项问题给触发条件、File:Line、影响和可核对依据，不用风格偏好扩大工作。缺证据与确认缺陷分开。所有 profile 均检查修改是否优先落在 Ascend 私有层；公共层变化须有可复现的后端无关契约缺失或通用瓶颈证据、现有私有扩展点不足的解释，以及对其他后端影响的验证或明确未测范围。收益或目标算子通过本身不能作为扩大公共层的依据。

## pass-development

诊断：失败是否复现；PyTorch/spec/kernel/九齿/toolchain/runtime 谁负责；真实 dtype、shape、stride、mask、reference 与数值误差是什么。不要默认每个失败都该新增 SSA pass。检查修复方案能否改变该失败路径，现有 pass/emitter/策略是否已经足够。

最终：重写的 opcode/type/layout/def-use 前提与所有消费者语义；边界输入和未匹配路径；pass 注册、顺序、实际 trace 和变换前后 IR/source；共享层变化的后端无关依据；真实 NPU 导入和 handle backend；非目标回归、节点丢失及通过转 skip。禁止 kernel 名称分派、源字符串后处理、整算子模板、未经允许的精度放宽、skip/xfail、换 reference、删节点或其他 backend fallback。JIT、AOT、source-only、toolchain 和 runtime 分别声明。

## performance

诊断：目标工作负载先正确；瓶颈位于哪一层；提出的变化是否有真实 consumer；声明 kernel 时间还是端到端收益。固定输入矩阵、精度、比较对象、收益目标和可接受回退，不能在看过结果后挑选指标。

最终：同一设备、工具链、输入和可比执行设置；warmup 与 compile 分离，调优成本单列；同步/计时边界一致；A/B/A 多轮原始样本与波动；cache 与进程隔离；整套声明矩阵的收益、回退及 correctness error。阻塞正确性队列的单例 wall time不能当kernel性能。编译器优化必须体现于 IR、源、launch 或 runtime；其他算子正确性和受影响性能也要检查，不能只报 geomean 隐藏回退。

## migration

本 profile 仅在明确继续旧迁移并要求独立审查时使用，读取根 SKILL.md 及 docs/history/legacy-migration/迁移规则表.md。检查旧规则当前是否仍必要、最小可验证迁移、已正确分支是否保持。不得将迁移中“只跑目标 tests/”、旧源码必需、固定规则编号等限制传给新开发与性能 profile。历史 finish 记录仅适用于其固定工具版本；新任务使用 KDA 当前证据门禁。

## Batch 1 映射与接口审查

核对 review_gate 路径、CLI、0/2/guard 返回码、schema v2 canonical identity 和固定锁未改变。
真实 Git 测试需覆盖工作树/索引/未跟踪/删除/执行位、冻结输入、快照篡改及无效报告；串行运行。

映射审查逐 task/device/launch/core 查证据，检查有效 groups、NA/invalid/compact、单位和样本。
Wiki 七项症状只作为 hypothesis；九个 pattern 和四个 technique 不因映射变成已实现。
需要实际 AST symbol、匹配 guard、consumer 和下游能力边界。身份与报告原件冻结，
不以只含路径的摘要替代证据；KDA 负责实验结果，msopprof 负责 profiler 字段，不复制解析器。
