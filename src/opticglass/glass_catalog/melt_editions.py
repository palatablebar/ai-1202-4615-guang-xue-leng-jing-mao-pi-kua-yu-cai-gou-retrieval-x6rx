import json
from typing import Any, Dict, List, Sequence, Tuple

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem, OpticBlankRejectedRow

_OPT_EMPTY_SENTINELS = {"", "-", "n/a", "null", "none", "未知"}


def opt_validate_stage_rows(
    opt_raw_batch: Sequence[Dict[str, Any]],
) -> Tuple[List[OpticBlankCatalogItem], List[OpticBlankRejectedRow]]:
    opt_ok: List[OpticBlankCatalogItem] = []
    opt_bad: List[OpticBlankRejectedRow] = []
    opt_seen_keys = set()

    for opt_idx, opt_rec in enumerate(opt_raw_batch):
        if not isinstance(opt_rec, dict):
            opt_bad.append(OpticBlankRejectedRow(opt_idx, "", "OPT_MALFORMED_ROW", "blank row must be dict"))
            continue
        opt_iid = str(opt_rec.get("blank_id", opt_rec.get("item_id", ""))).strip()
        opt_ttl = str(opt_rec.get("title", opt_rec.get("blank_title", ""))).strip()
        opt_zn = str(opt_rec.get("glass_series", opt_rec.get("zone", ""))).strip()
        opt_cd = str(opt_rec.get("spec_code", opt_rec.get("code", ""))).strip()

        if opt_iid.lower() in _OPT_EMPTY_SENTINELS:
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_MISSING_ID", "missing blank_id"))
            continue
        if opt_iid in opt_seen_keys:
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_DUPLICATE_BATCH_ID", "duplicate blank_id"))
            continue
        if opt_ttl.lower() in _OPT_EMPTY_SENTINELS or opt_zn.lower() in _OPT_EMPTY_SENTINELS or opt_cd.lower() in _OPT_EMPTY_SENTINELS:
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_MISSING_REQUIRED_FIELD", "blank title/zone/code missing"))
            continue

        opt_rtags = opt_rec.get("tags", [])
        if not isinstance(opt_rtags, list) or not [t for t in opt_rtags if str(t).strip()]:
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_EMPTY_TAGS", "blank tags empty"))
            continue
        opt_tags = tuple(str(t).strip() for t in opt_rtags if str(t).strip())

        try:
            opt_mv = float(opt_rec.get("refractive_tol", opt_rec.get("base_metric", -1.0)))
            opt_sv = float(opt_rec.get("opt_base_score", opt_rec.get("base_score", -1.0)))
            opt_ep = max(1, int(opt_rec.get("exposure_pos", 1)))
        except (TypeError, ValueError):
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_INVALID_NUMERIC", "invalid refractive_tol or score"))
            continue

        if opt_mv < 0.0:
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_NEGATIVE_METRIC", f"refractive_tol {opt_mv} < 0"))
            continue
        if not (0.0 <= opt_sv <= 1.0):
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_SCORE_OUT_OF_RANGE", f"opt_base_score {opt_sv} out of range"))
            continue

        opt_ws = str(opt_rec.get("window_start", "2026-01-01T00:00:00Z")).strip()
        opt_we = str(opt_rec.get("window_end", "2027-06-01T00:00:00Z")).strip()
        if opt_we <= opt_ws:
            opt_bad.append(OpticBlankRejectedRow(opt_idx, opt_iid, "OPT_INVALID_WINDOW", "opt_win_end <= opt_win_start"))
            continue

        opt_std_keys = {
            "blank_id", "item_id", "title", "blank_title", "glass_series", "zone",
            "spec_code", "code", "tags", "refractive_tol", "base_metric",
            "opt_base_score", "base_score", "exposure_pos", "is_new",
            "window_start", "window_end", "extra_meta",
        }
        opt_meta = dict(opt_rec.get("extra_meta", {})) if isinstance(opt_rec.get("extra_meta"), dict) else {}
        for opt_mk, opt_mv2 in opt_rec.items():
            if opt_mk not in opt_std_keys:
                opt_meta[opt_mk] = opt_mv2

        opt_seen_keys.add(opt_iid)
        opt_ok.append(
            OpticBlankCatalogItem(
                blank_id=opt_iid,
                blank_title=opt_ttl,
                glass_series=opt_zn,
                blank_code=opt_cd,
                opt_tags=opt_tags,
                refractive_tol=opt_mv,
                opt_base_score=opt_sv,
                blank_exp_pos=opt_ep,
                blank_is_new=bool(opt_rec.get("is_new", False)),
                opt_win_start=opt_ws,
                opt_win_end=opt_we,
                opt_meta=opt_meta,
            )
        )
    return opt_ok, opt_bad


def opt_serialize_catalog(glass_blanks: Sequence[OpticBlankCatalogItem]) -> str:
    opt_ord = sorted(glass_blanks, key=lambda x: x.blank_id)
    return json.dumps([it.serialize_opt_item() for it in opt_ord], ensure_ascii=False, sort_keys=True)


def opt_deserialize_catalog(opt_blob: str) -> List[OpticBlankCatalogItem]:
    opt_raw = json.loads(opt_blob)
    opt_out: List[OpticBlankCatalogItem] = []
    for opt_e in opt_raw:
        opt_out.append(
            OpticBlankCatalogItem(
                blank_id=str(opt_e["blank_id"]),
                blank_title=str(opt_e["title"]),
                glass_series=str(opt_e["glass_series"]),
                blank_code=str(opt_e["spec_code"]),
                opt_tags=tuple(opt_e["tags"]),
                refractive_tol=float(opt_e["refractive_tol"]),
                opt_base_score=float(opt_e["opt_base_score"]),
                blank_exp_pos=int(opt_e.get("exposure_pos", 1)),
                blank_is_new=bool(opt_e.get("is_new", False)),
                opt_win_start=str(opt_e["window_start"]),
                opt_win_end=str(opt_e["window_end"]),
                opt_meta=dict(opt_e.get("extra_meta", {})),
            )
        )
    return opt_out
