> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 光学棱镜毛坯跨语采购检索（`opticglass`）

面向**精密光学器件采购工程师**的纯 Python 3.11 标准库后端服务，围绕**中英德光学玻璃牌号与镀膜规格询盘单**提供在线检索、目录暂存发布与回滚、禁售与窗口校验、双时点遥测兼容及回执审计能力，最终输出**经跨语词表对齐与批次合规过滤的毛坯料号清单**。

## 核心特性

- **零第三方依赖**：全程仅使用 Python 3.11 标准库（`sqlite3`、`http.server.ThreadingHTTPServer`、`dataclasses`、`argparse`、`unittest`），无需联网装包。
- **持久化状态与版本传播**：内置 SQLite WAL 账本与原子 JSON 回执导出，维护 `lexicon`、`catalog`、`restriction`、`telemetry` 四维世代号。
- **双形态交互**：提供结构化 CLI 子命令与 JSON HTTP API，内置 `sample_data/baseline_seed.json` 与 `sample_data/dirty_scenario.json`。

## 模块结构

- **M1 `multilingual_terms`（中英德牌号跨语对齐）**：对齐中英德光学牌号与变音符号并保留原始查询偏移。
- **M2 `glass_catalog`（毛坯目录增量与回滚）**：隔离坏格式熔炼批次并支持乐观锁发布与撤单回滚。
- **M3 `export_spec_gate`（环保与出口禁运核验）**：按无铅合规与半开供应窗口拦截禁供光学毛坯批次。
- **M4 `crosslang_recall`（跨语词表与参数召回）**：融合标准化牌号倒排与折射率参数近邻双路 RRF 召回。
- **M5 `melt_batch_metrics`（熔炼双时点质检读数）**：读取双时点合规的应力双折射读数并在缺测时回退目录值；隔离禁运批读数、标注在途待复测并输出完整公差证据链。
- **M6 `prism_ranker`（毛坯采购候选排序）**：综合跨语命中秩次、光学公差与交期余量产出清单；支持询盘公差上限硬门限，同等匹配下近期实测公差更小者优先。
- **M7 `sourcing_receipt`（询盘回执与词表锁版）**：签发绑定跨语词表与目录世代的询盘回执并拦截旧版本。

## 快速开始

```bash
# 1. 初始化数据并检查状态
PYTHONPATH=src python3 -m opticglass init-db
PYTHONPATH=src python3 -m opticglass status

# 2. 执行常规查询与脏数据退化演示
PYTHONPATH=src python3 -m opticglass search-blanks --query "N-BK7 棱镜 无铅" --at "2026-12-02T10:00:00Z"
PYTHONPATH=src python3 -m opticglass demo-dirty

# 3. 启动 HTTP 服务（默认端口 18254）
PYTHONPATH=src python3 -m opticglass serve --host 0.0.0.0 --port 18254
```

## 运行测试

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
pytest -q
```

## Docker Compose 部署

```bash
docker compose up -d --build
curl -s http://127.0.0.1:18254/healthz
```

更多契约与运维细节请参阅 `docs/SPEC.md`、`docs/DEPTH.md` 与 `docs/RUNBOOK.md`。
