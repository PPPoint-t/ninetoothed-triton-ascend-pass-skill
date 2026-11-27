# 三路映射协议

数据流：summary v2 的有效指标 → 七项症状假设 → Wiki 稳定 ID → 九齿 AST 符号候选。
映射表在 mappings/ascend-optimization-map.json，结构在 mappings/schema.json。
完整人工表只维护在性能 Skill 的测量契约。不得据映射结果自动修改编译器。

## 只读工具

```bash
python "$NT_SKILL_ROOT/scripts/check_mapping.py" \
  --wiki-root "$NT_WIKI_ROOT" --ninetoothed-root "$NT_NINETOOTHED_ROOT"
python "$NT_SKILL_ROOT/scripts/map_profile.py" --summary "$SUMMARY_JSON"
```

check_mapping 也接受 NT_WIKI_ROOT/NT_NINETOOTHED_ROOT。它验证本地 JSON Schema
受支持子集、所有七项枚举、九个 pattern/四个 technique 全集、Wiki 页的症状绑定与真实
Python AST qualified_symbol，不导入编译器。--details 返回页面/源码摘要与全部绑定。
Wiki 当前平面 YAML 列表用严格受限读取器检查；格式变化会失败，不能静默猜测。

map_profile 只接受 msopprof compute summary schema_version=2，结果写 stdout。
0 表示有效结构被处理，2 表示输入无效。没有假设仍可返回 0，调用方必须读 rejected/unavailable。
它不是通用 JSON Schema 引擎；校验明确消费的 v2 字段和样本契约，不宣称验证全部外部 schema。
处理之前必须另行 check_mapping；输出 requires_mapping_check 明确提示此要求。

## 指标有效性与范围

- 不从 headline 或 profiler_findings 直接下结论，只读取 tasks[].metrics[] 原字段与 samples。
- 每个 task 保留 op_name、device_id、launch_index、source；每种 core_type 独立处理。
  不把 AIC/AIV 混算，不把核样本当重复 launch，不把 Task 时间当 API/端到端延迟。
- metric 必须来自已请求且实际捕获的 group；当前自动规则使用 PipeUtilization。
  所需组缺失、未请求、缺值/NA/invalid/越界、compact 缺样本时拒绝相关规则。
- 样本必须有唯一正 row、有效 core time、有限非负 value、合法 scale，statistics 与
  样本一致。真实零是有效观测；百分比越界数据原件保留，但不支持自动映射。
- 同一规则的输入来自同一核类型、同一导出表和完全相同 row/block/sub-block 集合；
  无效的相关输入不能省略成零以制造另一个比值。partial 的其他有效维度仍可使用。
- source 的词法父目录必须等于当前 task.source，且该 CSV 必须出现在 processed_files；
  不读取原始 CSV，也不按本机 CWD 解析 portable 路径。unavailable_fields 中被 producer
  完全省略的相关字段同样阻止该 task/core 规则，不能仅检查 metrics 内已有条目。
- MTE2/compute、计算主导、Scalar 主导和非零等待只是可证伪假设；活跃度不证明饱和。
  memory_bound/vector_bound 原始 derived 是启发，若使用应保留 formula/inputs 并回查原行。
- resource-limit 需要真实编译分配/live buffers；launch-overhead 需要 Host/JIT/独立计时。
  二者在输出 unavailable 中列明，不能由 operator summary 猜测。

## 知识与代码绑定

七项症状为 scalar-overhead、memory-bound、compute-bound、sync-stall、core-imbalance、
resource-limit、launch-overhead。自动输出一律 symptom_basis=hypothesis。
Wiki 的 observed、implementation_status、validation 不能由适配器升级。

每个知识条目记录 wiki_id/kind/symptoms/guards/boundary/targets；target 记录仓库相对 path、
qualified_symbol 和 capability：existing-consumer 表示入口已有消费者；extension-point
表示可扩展点；requires-new-analysis 表示必须先补证明；downstream-only 表示不能在九齿
直接生成等价能力。这些状态只解释映射，不是优化已实现的认证。

现有 Ascend 私有重写位于 backends/triton_ascend.py，没有预设独立私有 passes 文件。
共享 AnalyzeEffects 不是完整 alias/effect 证明；现有 emitter 入口不能证明 LICM、二遍归约、
满块分离、C/V 控制或 L2 swizzle 已实现。architectures=[] 也不是所有型号支持。

## 采集、比较与冻结

采集使用 msopprof helpers/collect_compute.sh（内部 profile_run.py），再调用
helpers/summarize_profile.py --capture/--output；移动采集后的恢复用 --raw。
collector 返回 0/1/2；summarizer 返回 2 可能已经产生 partial summary，需核对文件与 status。
比较调用 helpers/compare_summaries.py --a --b --output，新目录保存结果；B-A 无验收 verdict。

调用方在 KDA evidence 中保存 summary 原字节 SHA-256、mapping/schema/脚本摘要、
check_mapping --details 输出、Wiki revision/页摘要、源码 revision/工作树身份及原始指标行引用。
结果同时绑定 case、实验 candidate、设备与执行设置，实际 IR/source/pass trace 独立冻结。
review freeze 逐个包含原件，不能只冻结带路径的摘要。报告保留原始来源和拒绝原因。
性能验收使用 KDA 的同卡交错 benchmark，不能使用 profiler replay 代替。
Wiki case v2 先绑定实验与 final review，再按正式发布流程处理，不自动提升知识状态。
