# 历史批次恢复

本目录保存退役迁移流程的规则、清单、执行协议与当时验收正文，均为历史资料。
这些结果不是当前九齿编译器正确性、性能或设备健康声明。旧脚本不再位于活动目录。

最后保留完整历史执行器的已提交版本为 `d12ef5e2553f75c7a7a265afe34d4996655a5760`（Batch 1）。
批次自身若记录了更精确的工具 commit 或工作流摘要，应以该身份为准。
先保全批次、原始日志、源/目标/规范版本、Git 索引与工作树、设备隔离标记和解释器信息；
不要在当前工作树恢复旧文件，也不要把历史回归清单当作当前测试全集。

在明确的新恢复路径只读检出历史源码，例如：

```bash
git -C "$NT_SKILL_ROOT" worktree add --detach "$NT_LEGACY_SKILL_CHECKOUT" d12ef5e2553f75c7a7a265afe34d4996655a5760
python "$NT_LEGACY_SKILL_CHECKOUT/scripts/workflow.py" status --batch "$NT_PASS_BATCH"
```

NT_LEGACY_SKILL_CHECKOUT 必须是未使用的新路径；检出操作不覆盖当前修改，也不自动运行设备。
status 是只读查询；recover 会写检查点，必须先确认批次副本与历史工具身份，并保留原件。
旧 Markdown 批次不能直接改版本号变成 KDA 任务：将各项历史结果作为有来源/摘要的外部证据，
按 KDA 当前 task/identity/results 协议重新建立执行身份、基线、完整输入与回归集合。

设备执行统一使用当前 ntops 物理锁、健康与隔离协议。历史脚本的设备入口只供调查，
不得与当前队列并行，不删除隔离标记、不换锁根、不默认换卡或 reset；
没有同一设备协议的承接接口时记录阻塞，只继续非设备分析。进程退出不等于设备已恢复。

迁移中的语义边界仍按新开发 Skill 与独立审查规范：先复现、按 opcode/type/layout/def-use
选择最小修复，分别保存 source/build/runtime 证据，不能以旧规则存在为迁移理由。
