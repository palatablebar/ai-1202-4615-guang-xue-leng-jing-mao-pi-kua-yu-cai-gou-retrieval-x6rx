# 光学棱镜毛坯跨语采购检索架构与工程深度登记

- **所属领域**：AI/ML — 搜索与推荐（跨语言检索与术语义对版本生效）
- **服务角色**：面向精密光学器件采购工程师，承接中英德光学玻璃牌号与镀膜规格询盘单并输出经跨语词表对齐与批次合规过滤的毛坯料号清单
- **运行依赖**：Python 3.11 纯标准库（零第三方依赖），持久化基于 SQLite WAL 与原子 JSON 导出
- **跨模块版本传播**：词典（lexicon）、目录（catalog）、限制/授权（restriction）、遥测（telemetry）四维世代号经 SQLite 台账单调推进，并在回执核验与反馈提交时严格校对

## 功能模块

| 编号 | 模块名称 | 职责摘要 | 核心文件 | 验证测试 |
| --- | --- | --- | --- | --- |
| M1 | 中英德牌号跨语对齐 | 对齐中英德光学牌号与变音符号并保留原始查询偏移。 | `src/opticglass/multilingual_terms/contracts.py`, `src/opticglass/multilingual_terms/cross_glossary.py`, `src/opticglass/multilingual_terms/service.py` | `tests/test_multilingual_terms.py` |
| M2 | 毛坯目录增量与回滚 | 隔离坏格式熔炼批次并支持乐观锁发布与撤单回滚。 | `src/opticglass/glass_catalog/contracts.py`, `src/opticglass/glass_catalog/melt_editions.py`, `src/opticglass/glass_catalog/service.py` | `tests/test_glass_catalog.py` |
| M3 | 环保与出口禁运核验 | 按无铅合规与半开供应窗口拦截禁供光学毛坯批次。 | `src/opticglass/export_spec_gate/contracts.py`, `src/opticglass/export_spec_gate/rohs_guard.py`, `src/opticglass/export_spec_gate/service.py` | `tests/test_export_spec_gate.py` |
| M4 | 跨语词表与参数召回 | 融合标准化牌号倒排与折射率参数近邻双路 RRF 召回。 | `src/opticglass/crosslang_recall/contracts.py`, `src/opticglass/crosslang_recall/bilingual_index.py`, `src/opticglass/crosslang_recall/service.py` | `tests/test_crosslang_recall.py` |
| M5 | 熔炼双时点质检读数 | 读取双时点合规的应力双折射读数并在缺测时回退目录值；隔离禁运批读数并标注在途待复测。 | `src/opticglass/melt_batch_metrics/contracts.py`, `src/opticglass/melt_batch_metrics/anneal_feed.py`, `src/opticglass/melt_batch_metrics/service.py` | `tests/test_melt_batch_metrics.py` |
| M6 | 毛坯采购候选排序 | 综合跨语命中秩次、光学公差与交期余量产出清单；按询盘公差上限硬门限剔除并为每个料号附公差依据。 | `src/opticglass/prism_ranker/contracts.py`, `src/opticglass/prism_ranker/optical_rank.py`, `src/opticglass/prism_ranker/tolerance_gate.py`, `src/opticglass/prism_ranker/service.py` | `tests/test_prism_ranker.py`, `tests/test_tolerance_gate.py` |
| M7 | 询盘回执与词表锁版 | 签发绑定跨语词表与目录世代的询盘回执并拦截旧版本。 | `src/opticglass/sourcing_receipt/contracts.py`, `src/opticglass/sourcing_receipt/rfq_audit.py`, `src/opticglass/sourcing_receipt/service.py` | `tests/test_sourcing_receipt.py` |

## 深度陷阱登记表

| 陷阱编号 | 业务边界与故障场景 | 处理位置 | 验证测试 |
| --- | --- | --- | --- |
| TRAP-19 | 禁售与授权有效窗口严格按左闭右开 [start, end) 判定，起止边界不误放也不误杀 | `src/opticglass/export_spec_gate/rohs_guard.py` | `tests/test_export_spec_gate.py::TestOpticBlankRestriction::test_half_open_window_boundary` |
| TRAP-22 | 词典同义等价组按对称关系归并，并对生效窗口重叠且映射冲突的规则发出告警 | `src/opticglass/multilingual_terms/cross_glossary.py` | `tests/test_multilingual_terms.py::TestOpticBlankLexicon::test_equivalence_and_overlap_detection` |
| TRAP-23 | 目录发布与回滚校验预期世代号（乐观锁），冲突返回冲突异常，回滚时世代继续单调递增 | `src/opticglass/glass_catalog/service.py` | `tests/test_glass_catalog.py::TestOpticBlankCatalog::test_optimistic_lock_and_monotonic_restore` |
| TRAP-25 | 输入含全角字符或 Unicode 组合音标时先做规范化匹配，并精确回溯原始字符偏移区间 | `src/opticglass/multilingual_terms/cross_glossary.py` | `tests/test_multilingual_terms.py::TestOpticBlankLexicon::test_unicode_nfkc_preserves_char_spans` |
| TRAP-26 | 回执与审计快照经临时文件刷盘后原子替换写入，服务重启后可完整回读状态 | `src/opticglass/sourcing_receipt/rfq_audit.py` | `tests/test_sourcing_receipt.py::TestOpticBlankAudit::test_atomic_receipt_export_and_reload` |
| TRAP-35 | 回执绑定词典/目录/限制/遥测四维世代摘要，任一上游变更后沿用旧回执立即拦截 | `src/opticglass/sourcing_receipt/service.py` | `tests/test_sourcing_receipt.py::TestOpticBlankAudit::test_stale_receipt_rejected_after_mutation` |
| TRAP-42 | 结合词条倒排与代码编码双路召回并采用倒数秩融合（RRF）生成稳定候选集 | `src/opticglass/crosslang_recall/bilingual_index.py` | `tests/test_crosslang_recall.py::TestOpticBlankRecall::test_dual_channel_rrf_fusion` |
| TRAP-43 | 禁售/停权规则独立于目录快照持久化，目录回滚至旧世代后不会复活已禁售项 | `src/opticglass/export_spec_gate/service.py` | `tests/test_export_spec_gate.py::TestOpticBlankRestriction::test_restriction_survives_catalog_restore` |
| TRAP-45 | 严格匹配无命中时按预设层级记录放宽轨迹或返回明确零结果/拒答状态码 | `src/opticglass/crosslang_recall/bilingual_index.py` | `tests/test_crosslang_recall.py::TestOpticBlankRecall::test_zero_result_or_relaxation_trace` |
| TRAP-50 | 监测实验分组流量配比偏斜（SRM）及异常失败率，超阈值立即触发护栏告警与熔断 | `src/opticglass/melt_batch_metrics/anneal_feed.py` | `tests/test_melt_batch_metrics.py::TestOpticBlankTelemetry::test_srm_guardrail_breach_detection` |
| TRAP-53 | 上游词典、目录、禁售或遥测任一变更均推进对应世代位并向回执与审计模块实时传播 | `src/opticglass/sourcing_receipt/service.py` | `tests/test_sourcing_receipt.py::TestOpticBlankAudit::test_edition_vector_propagation` |
| TRAP-54 | 脏查询、空白字符或过期凭据进入请求链时优雅退化并返回清晰可观测状态，不崩溃 | `src/opticglass/multilingual_terms/service.py` | `tests/test_multilingual_terms.py::TestOpticBlankLexicon::test_dirty_query_graceful_degradation` |
| TRAP-60 | 采购清单每个料号必须携带可审计的折射率公差依据（实测/目录标称、ppm 值、双时点、原始单位），无法溯源的数值不得进清单 | `src/opticglass/prism_ranker/tolerance_gate.py`, `src/opticglass/melt_batch_metrics/anneal_feed.py` | `tests/test_tolerance_gate.py::TestToleranceEvidence` |
| TRAP-61 | 晚于查询时刻到达（或未来采样）的退火读数不得伪装为已确认证据：保持当前已确认值/目录标称并打 `pending_recheck` 待复测标记，读数到达后自动消除 | `src/opticglass/melt_batch_metrics/anneal_feed.py` | `tests/test_tolerance_gate.py::TestLateAnnealReading` |
| TRAP-62 | 召回同等匹配时，近期实测公差更小（经时间衰减）的候选排前，目录回退候选不享受实测加分 | `src/opticglass/prism_ranker/optical_rank.py` | `tests/test_tolerance_gate.py::TestToleranceRanking::test_smaller_measured_tolerance_ranks_ahead_on_tie` |
| TRAP-63 | 实测确认值超出询盘公差上限（支持 ppm/ppb 换算与文本解析）的批次硬性剔除至 `tolerance_rejected`，不得列为达标；仅目录/在途候选不因不可见读数被剔，避免阻塞缺货急单 | `src/opticglass/prism_ranker/tolerance_gate.py` | `tests/test_tolerance_gate.py::TestToleranceHardGate` |
| TRAP-64 | 禁运/停权批的极端读数完全隔离（`quarantined_blank_ids`），不进入在售候选 z-score 标准化，不改变任何在售候选的排位与分数 | `src/opticglass/melt_batch_metrics/anneal_feed.py`, `src/opticglass/pipeline.py` | `tests/test_tolerance_gate.py::TestEmbargoQuarantine` |
