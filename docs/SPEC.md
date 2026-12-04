# 光学棱镜毛坯跨语采购检索接口与数据契约规范

## 1. 服务定位

- **包名**：`opticglass`
- **使用角色**：精密光学器件采购工程师
- **主业务对象**：中英德光学玻璃牌号与镀膜规格询盘单
- **主业务结果**：经跨语词表对齐与批次合规过滤的毛坯料号清单
- **核心指标字段**：`refractive_tol`（标准单位 `ppm`，兼容辅助单位 `ppb`，换算倍率 `0.001`）
- **业务分区字段**：`glass_series`

## 2. SQLite WAL 数据表清单

| 表名 | 角色 | 主键 / 唯一约束 |
| --- | --- | --- |
| `opt_edition_ledger` | 四维世代台账（lexicon/catalog/restriction/telemetry） | `PRIMARY KEY (opt_domain_slot)` |
| `opt_lexicon_rules` | 词典映射与生效时间窗规则 | `PRIMARY KEY (opt_rule_id)` |
| `opt_active_blanks` | 在线主目录记录 | `PRIMARY KEY (blank_id)` |
| `opt_staged_blanks` | 暂存待发布批次（坏行已隔离） | `PRIMARY KEY (opt_batch_id, blank_id)` |
| `opt_catalog_snapshots` | 历史目录世代全量快照 | `PRIMARY KEY (opt_generation)` |
| `opt_restriction_rules` | 禁售/停权独立约束表（不随目录回滚覆盖） | `PRIMARY KEY (blank_id, opt_win_start)` |
| `opt_telemetry_feed` | 双时点（采样/到达）遥测与实验观测流水 | 索引 `(blank_id, opt_sampled_at)` |
| `opt_issued_receipts` | 已签发回执与四维世代摘要台账 | `PRIMARY KEY (opt_receipt_id)` |
| `opt_runtime_state` | 授权凭据、Schema 版本与熔断开关状态 | `PRIMARY KEY (opt_state_key)` |

## 3. HTTP API 端点与状态码

- `GET /healthz` → `200 OK`：返回 WAL 模式、各表计数、四维世代与熔断状态。
- `GET /routes` → `200 OK`：返回全部已注册路由清单。
- `GET /api/v1/editions` → `200 OK`：返回当前四维世代号与有效 Schema。
- `GET|POST /api/v1/blanks` → `200 OK`：执行主查询，返回 `blank_offers`、词典解析、可见性决策、召回轨迹、遥测摘要及绑定世代的 `receipt`。每个 `blank_offers` 条目携带 `tolerance_basis`（折射率公差依据：`telemetry_live` 实测 / `catalog_fallback` 目录标称、所用 ppm 值、目录标称值、读数采样与到达时点、原始读数单位、待复测标志）。支持可选询盘公差上限：GET 用 `tol_limit`/`tol_unit`（或 `tolerance_limit`）查询参数，POST 用同名 JSON 字段，单位支持 `ppm`/`ppb`（自动换算）；也可直接在查询文本写 `公差<=4ppm`、`5000ppb 以内`。实测确认值超上限的批次进入 `tolerance_rejected` 且不列入 `blank_offers`；晚于查询时刻到达的退火读数只触发 `pending_recheck_blank_ids` 待复测标记，不伪装为已确认证据。禁运/停权批读数列入 `telemetry.quarantined_blank_ids`，不参与在售候选标准化统计。
- `POST /api/v1/lexicon` → `200 OK` / `400 Bad Request`：写入或更新词典规则并递增 `lexicon` 世代。
- `POST /api/v1/catalog/stage` → `200 OK`：校验待发布批次，合法行写入暂存表，非法行原样返回至 `rejected`。
- `POST /api/v1/catalog/publish` → `200 OK` / `409 Conflict`：校验 `expected_generation` 乐观锁后签发新世代。
- `POST /api/v1/catalog/restore` → `200 OK` / `409 Conflict`：按历史快照恢复主目录并继续递增目录世代号，保留独立禁售约束。
- `POST /api/v1/restrictions` / `POST /api/v1/grants` / `POST /api/v1/telemetry` → `200 OK`：分别推进 `restriction` / `telemetry` 世代。
- `GET /api/v1/receipts/<receipt_id>` → `200 OK`（有效） / `409 Conflict`（世代已漂移） / `404 Not Found`。
- `POST /api/v1/receipts/<receipt_id>/feedback` → `200 OK` / `409 Conflict`（陈旧回执拦截）。

## 4. CLI 子命令约定

- `python3 -m opticglass init-db [--force]`：建表并幂等装载 `sample_data/baseline_seed.json`。
- `python3 -m opticglass status`：打印当前数据库状态与四维世代。
- `python3 -m opticglass search-blanks --query "..." [--at ...] [--zone ...] [--tol-limit ...] [--tol-unit ppm|ppb]`：执行单次查询并输出结构化 JSON，`--tol-limit` 设定询盘折射率公差上限（ppb 自动换算为 ppm）。
- `python3 -m opticglass demo-dirty`：一键演示脏查询退化、零结果轨迹与坏行隔离。
- `python3 -m opticglass stage / publish / restore / verify-receipt / feedback`：直接从终端验证目录发布、回滚与回执防漂移。
