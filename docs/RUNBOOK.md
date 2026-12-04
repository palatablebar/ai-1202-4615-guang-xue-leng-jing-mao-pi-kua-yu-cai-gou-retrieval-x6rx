# 光学棱镜毛坯跨语采购检索运行与验收手册

## 1. 本地直接运行（零装包）

```bash
PYTHONPATH=src python3 -m opticglass init-db --force
PYTHONPATH=src python3 -m opticglass status
PYTHONPATH=src python3 -m opticglass search-blanks --query "N-BK7 棱镜 无铅" --at "2026-12-02T10:00:00Z"
# 带询盘公差上限（ppb 自动换算为 ppm），超限实测批进入 tolerance_rejected
PYTHONPATH=src python3 -m opticglass search-blanks --query "N-BK7 棱镜 无铅" --tol-limit 3500 --tol-unit ppb
PYTHONPATH=src python3 -m opticglass demo-dirty
```

## 2. 本地测试验证

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
pytest -q
```

## 3. 容器化启动与重启持久化检查

```bash
docker compose up -d --build
curl -s http://127.0.0.1:18254/healthz
curl -s http://127.0.0.1:18254/routes
docker compose restart
curl -s http://127.0.0.1:18254/api/v1/editions
docker compose down -v --remove-orphans
```

## 4. 常见问题排查

- **409 冲突（目录发布或回滚失败）**：先请求 `GET /api/v1/editions` 获取最新 `catalog` 世代号，再填入 `expected_generation`。
- **409 陈旧回执（反馈被拒）**：词典、目录、禁售约束或遥测读数之一发生过更新，需重新调用 `/api/v1/blanks` 获取新回执。
- **SQLite 路径覆盖**：通过环境变量 `OPTICGLASS_DB_PATH` 或命令行 `--db` 指定独立数据文件路径。
- **料号被列入 `tolerance_rejected`**：表示该批查询时点已确认的实测公差超过询盘上限（`OPT_TOLERANCE_LIMIT_EXCEEDED`），属硬性剔除；如对结果有疑义，核对 `tolerance_basis` 内的读数采样/到达时点与原始单位。
- **料号带 `pending_recheck`**：存在已采样但查询时刻尚未到达（或未来才采样）的退火读数，当前清单沿用已确认值或目录标称；待读数到达后的时刻重新查询，标记会自动消除。
- **禁运批读数不影响排位**：被禁售/停权料号的读数出现在 `telemetry.quarantined_blank_ids`，仅用于审计，不参与在售候选标准化与打分。
