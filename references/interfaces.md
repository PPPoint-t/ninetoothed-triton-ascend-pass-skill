# 职责与外部接口

| 组件 | 唯一职责与边界 |
| --- | --- |
| 本仓库 | 九齿领域指令、定向测试观测、优化映射、现有独立 review gate |
| KDA-Ninetoothed | 任务契约、Stage 1/2、候选/实验身份、结果矩阵、恢复及 Wiki 交接 |
| ntops 当前执行器 | 物理设备锁、健康与隔离、正确性及 benchmark；沿用当前实际协议 |
| msopprof-report-skill | 准备好的 workload 的 profile 采集、summary v2 和比较；不管理设备 |
| CompilerWiki-Ascend | 机制、适用前提、反例、稳定 ID 与受控枚举；不运行实验 |
| ninetoothed | 实际 IR、pass、emitter、ABI、materializer；映射只定位候选入口 |

调用方从 KDA 配置 paths.ninetoothed、ntops_lab、compiler_wiki、msopprof_skill、
performance_skill、review_skill 和 execution.python 解析实际路径。
相对路径以配置文件目录为基准。不要把源版本与目标工作区混用。

保持三个子 Skill 的名称和相对目录；review 入口始终为
skills/ninetoothed-compiler-review/scripts/review_gate.py。该脚本采用标准库：

| 命令 | 参数 | 结果 |
| --- | --- | --- |
| freeze | --output、重复 --repo name=path、--contract、重复 --evidence/--policy | stdout 候选 ID，成功 0；失败 2 |
| check | --candidate | stdout 当前候选 ID，成功 0；失败 2 |
| gate | --candidate、--review、--verification | 当前 final 审查和验证通过为 0；不完整/过期为 2 |
| guard | -- command args | 前台 argv 直接执行；子进程返回码透传，信号为 128+signal |

保持 candidate.json schema=2、canonical JSON 的 candidate_id 算法，以及 repos/inputs/patches、
trees/index-trees/input 副本契约。审查契约必须是独立 JSON；实验 TOML 另作 policy/evidence。
实验 candidate ID 与 review snapshot ID 是不同命名空间，Wiki review_ref.skill 保持
ninetoothed-compiler-review。freeze/check/gate/guard 沿用固定用户协作锁，不能绕开。

新开发读取 KDA skills/nt-perf-task/SKILL.md、docs/evidence.md、docs/workspace.md
及 docs/wiki-integration.md，采用 ntops 现有统一 validate/benchmark CLI。
不要复制过时 NTOPS_* 环境变量调用。--device-num 是设备数量，不是物理卡号。
ASCEND_RT_VISIBLE_DEVICES 由用户/执行器明确设置；未设置时按 KDA 配置，显式空值报错。

外部 profiler 必须在同一设备锁和健康协议内执行。当前 KDA 文档说明公共 CLI 没有通用
profiler-command；接口未就绪时停止采集并记录缺口，不能只限制可见性而无锁运行。
旧迁移执行器已在初始公开发布前退役。历史规则和验收记录见
[历史迁移档案](../docs/history/legacy-migration/recovery.md)。

全局 review 锁与物理设备锁职责独立；review gate 本身不认证独立会话，也不执行测试。
