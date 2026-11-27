# 性能测量与审查契约

## 固定比较问题

开始前记录：

| 项目 | 必需信息 |
| --- | --- |
| 工作负载 | 全部 shapes、dtypes、layout/stride、特殊值、seed、输入规模分布 |
| 比较对象 | 当前九齿 baseline、候选，或明确注明的其他库实现；是否等价融合 |
| 正确性 | 参考结果、既定阈值、目标矩阵当前通过证据 |
| 指标 | compile、kernel 或端到端时间；计时包含和排除的成本 |
| 环境 | 物理设备、profile、运行时/编译器版本、导入路径、进程与环境 |
| 协议 | warmup、重复轮数、同步方式、缓存、交错顺序、异常处理 |
| 目标 | 收益目标、允许回退、波动判断依据和预算 |
| 修改层 | 私有 pass/strategy/materializer 等最窄落点；涉及公共层时记录通用契约/瓶颈证据、私有扩展点不足原因及其他后端影响 |

没有通用的最佳重复次数或收益阈值。根据时长和波动选择足以回答本任务的问题的测量预算，并由 Reviewer 在看到候选结果前核对。

## 执行要点

- 使用支持目标 NPU 的事件或同步计时。CUDA 计时 helper 不能因接口相似就当作支持 NPU；检查实际实现并用可控实验核对计时范围。
- 编译及 autotune 放在 kernel 稳态计时之外；需要比较首调用成本时单独报告。区分热缓存、冷缓存和新进程，不把它们混成同一指标。
- baseline 与候选使用隔离且身份清楚的编译/调优缓存，不能读取对方产物。避免“切换源码但仍执行旧缓存”的假 A/B；不要清除用户的全局缓存。
- 同一独占健康设备使用 A/B/A 或多轮交错测量；记录原始样本和波动。设备状态或工具链变化后重新建立可比基线。
- 记录每个声明点，包括失败、回退和不稳定点。不要仅报告最佳值或删去不利 shapes；聚合需交代权重和未纳入点。
- 不把排队、进程启动、模型调用、设备隔离验证或阻塞正确性执行的总时长标记为 kernel 时间。

## 独立性能审查

Reviewer 同时检查源码正确性和性能证据，不以一张 speedup 表批准。至少回答：

1. baseline 和候选是否比较同一语义、工作负载、精度和硬件条件？
2. 声明的代码变化是否真正改变 IR、生成源码或 launch/runtime 路径？
3. 计时范围、同步、warmup、缓存和交错方式是否支持所声明指标？
4. 正确性是否在实际被测候选和目标集合上保持？
5. 收益是否超出波动，所有回退是否满足预先约定？
6. 是否错误地把局部 shape 或单一后端结论扩大为整体提升？
7. Ascend 专用优化是否留在私有层；公共层修改的通用性、必要性与其他后端影响是否有证据，而非只用 speedup 证明？

提交给共享审查器的候选同时绑定编译器、ntops.lab、基准脚本和配置身份。基准本身发生修改也需要解释与审查，测量结果应指向不可变原始证据。

## 完成与无收益

有收益的实现须通过确定性正确性门禁与有效独立审查，符合预先约定的性能目标及回退约束。没有收益也是有效的实验结论，但不能标记成已达成优化目标。

候选/契约改变、证据缺失、不可比较环境、无效 reviewer 输出或预算到顶都不产生批准。Builder 可提供反证，Reviewer 复核；保留完整 finding 历史，不通过多次重开审查洗掉问题。

## 三路优化映射表

本表与 mappings/ascend-optimization-map.json 对应。所有映射只产生候选假设；
路径相对编译器根。每条能力标签描述定位关系，不代表 Wiki 采用状态。

| Wiki ID | 症状假设 | 真实入口及能力状态 | 前提与边界 |
| --- | --- | --- | --- |
| `pattern-loop-invariant-scalar-hoisting` | scalar-overhead | `src/ninetoothed/compiler/passes.py::AnalyzeEffects` (requires-new-analysis)<br>`src/ninetoothed/backends/emitters/ssa.py::_emit_scf_for` (existing-consumer) | 支配、零迭代、异常、别名与副作用证明；区分每 program 不变量与 Host 不变量。尚无此 LICM pass；现有 AnalyzeEffects 不是完整 alias 分析。 |
| `pattern-range-safe-index-predicates` | scalar-overhead, resource-limit | `src/ninetoothed/ir/ssa.py::Type` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_cast_value` (existing-consumer)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.where` (existing-consumer) | 局部索引范围与 FP32 精确整数域分别证明；全局地址乘法前保持所需 i64，保留 memory mask。尚需完整范围分析，不缩窄用户数据。 |
| `pattern-full-tile-tail-mask-splitting` | scalar-overhead | `src/ninetoothed/backends/emitters/ssa.py::_combined_mask` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_source_bounds_mask` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_store_mask` (existing-consumer) | 证明完整 tile 所有地址合法；保留尾块、语义 mask、归约中性元。已有 mask consumer 不等于已有满块分离 pass。 |
| `pattern-core-aware-bounded-tiling` | scalar-overhead, core-imbalance, resource-limit | `src/ninetoothed/backends/triton_ascend.py::TritonAscendOptimizeSchedule.schedule_candidates` (extension-point)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.render_module` (existing-consumer)<br>`src/ninetoothed/compiler/driver.py::_launch_plan` (existing-consumer)<br>`src/ninetoothed/targets.py::PlatformProfile` (existing-consumer) | 独立任务与唯一写入；cap grid 必须带完整 grid-stride 覆盖；真实核数、整数范围与全部 live buffers 资源预算。共享 grid-stride consumer 有条件生效；Ascend profile 不因此自动启用核数感知。 |
| `pattern-streaming-reduction-state` | resource-limit, memory-bound | `src/ninetoothed/compiler/reductions.py::analyze_reductions` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_emit_reduce` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_emit_scf_for` (existing-consumer) | 可合并统计状态及全部消费者等价；冻结容差、特殊值、中性元和重读成本。现有归约分析不等于通用二遍归约实现。 |
| `pattern-grouped-tile-order` | memory-bound, scalar-overhead | `src/ninetoothed/backends/triton_ascend.py::TritonAscendOptimizeSchedule.schedule_candidates` (extension-point)<br>`src/ninetoothed/backends/emitters/ssa.py::_emit_linalg_dot` (existing-consumer)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.render_module` (extension-point) | 无跨 tile 顺序依赖，坐标统一消费；尾 group 全覆盖、唯一写入及整数范围。尚无 grouped 映射 consumer；不是 CATLASS off/dir 算法。 |
| `pattern-layout-aware-input-preparation` | memory-bound, scalar-overhead, launch-overhead | `src/ninetoothed/compiler/layout.py::analyze_layout_transfer` (existing-consumer)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.schedule_context` (existing-consumer)<br>`src/ninetoothed/compiler/layout_runtime.py::build_layout_transfer_validator` (existing-consumer) | 真实 stride、广播、别名、生命周期契约；计入物化与消费总成本。已有布局传输基础不等于自动 contiguous 决策。 |
| `pattern-bounded-constexpr-specialization` | launch-overhead | `src/ninetoothed/compiler/specialization.py::specialize_schedule_tiles` (existing-consumer)<br>`src/ninetoothed/compiler/driver.py::_launch_abi` (existing-consumer)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.render_module` (existing-consumer)<br>`src/ninetoothed/backends/materializers/triton_jit.py::_triton_specialization_key` (existing-consumer) | 逐 uses 区分结构常量与运行时值；签名、ABI、缓存和动态参数同步变化。不能只从 key 删除影响生成代码的值；需要 Host/JIT 证据。 |
| `pattern-dependency-aware-memory-interleaving` | sync-stall, resource-limit | `src/ninetoothed/ir/ssa.py::Operation` (existing-consumer)<br>`src/ninetoothed/compiler/passes.py::AnalyzeEffects` (requires-new-analysis)<br>`src/ninetoothed/backends/emitters/ssa.py::_emit_operation` (existing-consumer) | 读写别名、原子、同步和可观察顺序证明；实际下游流水与多缓冲分配。源码行序不保证 MTE/Vector 重叠；尚需依赖调度分析。 |
| `technique-automatic-cube-vector-separation` | sync-stall, core-imbalance | `src/ninetoothed/backends/triton_ascend.py::TritonAscendOptimizeSchedule.optimization_policy` (downstream-only)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.coerce_dot_args` (downstream-only) | 确认实际下游 C/V 分离、通信与同步；唯一副作用 owner 与切分后 liveness。Triton 没有 TileLang T.Scope 等价 consumer。 |
| `technique-l2-tile-swizzle` | memory-bound, compute-bound | `src/ninetoothed/backends/triton_ascend.py::TritonAscendOptimizeSchedule.schedule_candidates` (extension-point)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.render_module` (extension-point) | 独立 tile 排列及真实 L2/时间证据；下游自动 mapping、div/rem 与负载成本。CATLASS 内部算法未归档；不能声称 off/dir 与 GROUP_M 等价。 |
| `technique-onchip-buffer-planning` | resource-limit, sync-stall | `src/ninetoothed/backends/triton_ascend.py::TritonAscendOptimizeSchedule.schedule_candidates` (extension-point)<br>`src/ninetoothed/compiler/reductions.py::analyze_reductions` (existing-consumer)<br>`src/ninetoothed/targets.py::PlatformProfile` (downstream-only) | 真实物理 padding、dtype、mask、多缓冲与 live 临时量；下游实际分配与目标容量。九齿当前不是显式 UB/L1 allocator；不复制 TileLang 容量常量。 |
| `technique-triton-structured-memory-contract` | scalar-overhead, memory-bound | `src/ninetoothed/backends/emitters/ssa.py::_emit_pointer_load` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_load_source_tensor` (existing-consumer)<br>`src/ninetoothed/backends/emitters/ssa.py::_source_bounds_mask` (existing-consumer)<br>`src/ninetoothed/backends/emitters/triton.py::TritonTarget.load` (existing-consumer) | 分别核对 Structured 与 MemoryAccess 阶段；实际 TTIR、copy lowering、地址与 mask 契约。识别失败不直接证明标量化或 DMA 性能。 |

### 采集、解析与比较调用

先读取 KDA 的性能入口，由同一物理设备执行器持锁运行准备好的 profiling harness。
公共执行器没有 profiler-command 时停止采集并登记缺口，不使用无锁 shell runner。

```bash
PYTHON="$NT_PYTHON" bash "$MSOPPROF_SKILL/helpers/collect_compute.sh" \
  --op "$OP" --output "$PROFILE_RUN_DIR/capture" --label "$WORKLOAD_LABEL" \
  -- "${WORKLOAD_ARGV[@]}"
"$NT_PYTHON" "$MSOPPROF_SKILL/helpers/summarize_profile.py" \
  --capture "$PROFILE_RUN_DIR/capture" --output "$PROFILE_RUN_DIR/analysis"
"$NT_PYTHON" "$MSOPPROF_SKILL/helpers/compare_summaries.py" \
  --a "$BASELINE_SUMMARY" --b "$CANDIDATE_SUMMARY" --output "$NEW_COMPARISON_DIR"
python "$NT_SKILL_ROOT/scripts/check_mapping.py" \
  --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
python "$NT_SKILL_ROOT/scripts/map_profile.py" --summary "$PROFILE_RUN_DIR/analysis/summary.json"
```

目录必须新建且唯一；kernel-name 与 launch-count 按 msopprof 文档设置。summary 退出 2
时区分已生成 partial 与参数错误。compare 的 B-A 不带验收结论；KDA 另行绑定两臂 case、
工具链、物理设备和计时协议。所有症状为 hypothesis，不以 profiler replay 代替 benchmark。
