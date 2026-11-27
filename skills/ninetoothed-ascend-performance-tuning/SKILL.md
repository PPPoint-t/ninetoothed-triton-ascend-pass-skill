---
name: ninetoothed-ascend-performance-tuning
description: 在 NineToothed Ascend 正确性成立后，对 ntops.lab 工作负载开展可复现的性能分析、pass 与调度优化，并独立审查测量和代码。适用于性能基线、回退定位和优化，不用于历史迁移或用速度掩盖正确性失败。
---

# Ascend 性能调优

以明确的工作负载和测量目标为任务单位。可以优化正确性已通过的子集，但不得声称仍有失败的完整集合已进入全量性能验收。

## 开始前

- 定位 `${NT_NINETOOTHED_ROOT}` 和 `${NTOPS_LAB}`，记录源码和工作树身份、实际导入路径与工具链；保留用户现有修改和暂不提交 tests 的选择。
- 读取可用的 `ninetoothed-compiler-development`、`compiler-performance-tuning`，本 skill 的 [测量契约](references/measurement-contract.md)，以及当前设备管理协议。
- 对目标 workload 先运行正确性验证。数值误差、编译失败、设备错误先归因，必要时切换新 pass 开发 skill；不把正确性门禁改为性能权衡。
- 与独立 Reviewer 固定测量契约：比较对象、输入集合、计时指标、精度要求、收益目标、允许回退及执行预算。目标变更要留痕，不在看到结果后删去不利点。

## 优化循环

1. 冻结 baseline 的 IR、生成源码、pass trace、launch plan、工具链、缓存策略和正确性结果；用当前可运行基准重复测量，建立波动范围。
2. 定位瓶颈属于索引/布局、计算、内存、schedule、intrinsic、launch 或 host/runtime 开销，提出能被生成程序和测量共同证伪的假设。
3. 独立 Reviewer 审查假设、责任层和测量设计。没有可靠计时工具时先实现并验证最小基准入口，不能拿正确性队列的总耗时当 kernel 延迟。
4. Builder 实现最小优化；Ascend 专用语义重写、合法性及调度放私有 pass/strategy，设备、stream、缓存与 launch 优化优先放私有 materializer/runtime 路径。保持共享 IR，按语义/类型/layout/硬件能力选择合法变换。禁止按算子名 dispatch、手写整算子替代、无 consumer metadata 或静默精度降低。
5. 先复验正确性，再在同一健康独占设备按冻结契约交错比较 baseline 与候选。覆盖完整声明集合，保存逐点原始样本、汇总、误差和异常。
6. 冻结候选与证据，独立 Reviewer 用 `performance` profile 审查代码、测量和结论；修复或补测后重审。候选代码或测量契约变化使旧批准失效。
7. 仅在正确性、明确性能目标、回退约束和独立审查均满足时完成。效果不稳定、无收益或预算到顶时报告结论并保留任务未完成/无有效优化，不制造 speedup。

## 修改层边界

公共 frontend、IR、pass 和共享 emitter 的修改，必须先证明存在后端无关契约缺失或通用瓶颈，提供可复现依据，并说明现有私有扩展点为何不足。只做必要的最小共享改动，验证受影响的其他后端；未执行的后端明确列为未测。共享语言 emitter 保留语言共性，Ascend 数值 workaround 和设备调度不放入公共层。不能仅因实现方便或测得局部 speedup 就扩大公共改动。

## 执行约束

NPU 继续使用现有物理卡锁、隔离标记和恢复协议。测量不能与算子验证或其他 benchmark 占用同一卡；Reviewer 只发验证请求，统一执行器负责运行。不得自动 reset、清除隔离标记或更换锁根绕开已有状态。

正确性隔离队列使用的 launch blocking 和逐例新进程不直接构成异步 kernel 性能测试。性能阶段明确选择其计时方式和环境，仍保持正确性检查与设备管理；不为了计时关闭设备保护。

源码切换、基准配置和证据写入按共享审查协议使用 `guard` 协调；验证身份确认到审查及交付期间保持输入稳定，需补测时结束旧轮次并重新冻结。

共享 `ninetoothed-compiler-review` skill 负责独立审查流程；通过解析安装链接后的同级目录定位。缺失或失败时保留审查未完成，不能由 Builder 自批。不要复制 reviewer 循环到本 skill。

## 交付

中文报告给出目标矩阵、baseline/candidate 身份、真实命令、计时范围、重复方式、逐点速度及波动、数值误差、收益和回退、生成程序变化、审查处置与未覆盖范围。编译、kernel 和端到端时间分开。生产仓库外保存原始证据，不自动暂存、提交或推送。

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
