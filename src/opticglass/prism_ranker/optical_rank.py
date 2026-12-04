import math
from typing import Dict, List, Optional, Sequence, Tuple

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.crosslang_recall.contracts import OpticBlankRecallHit
from opticglass.melt_batch_metrics.contracts import OpticBlankResolvedSignal
from opticglass.prism_ranker.contracts import (
    OpticBlankRankedEntry,
    OpticBlankRejectedTolerance,
    OpticBlankToleranceBasis,
)
from opticglass.prism_ranker.tolerance_gate import (
    opt_apply_tolerance_gate,
    opt_build_tolerance_basis,
)


def opt_stable_softmax(opt_logits: Sequence[float], opt_temp: float = 1.0) -> List[float]:
    if not opt_logits:
        return []
    opt_t = max(1e-6, float(opt_temp))
    opt_sc = [float(x) / opt_t for x in opt_logits]
    opt_pk = max(opt_sc)
    opt_ex = [math.exp(x - opt_pk) for x in opt_sc]
    opt_dn = sum(opt_ex)
    if opt_dn <= 0.0:
        return [1.0 / len(opt_logits) for _ in opt_logits]
    return [v / opt_dn for v in opt_ex]


def opt_select_entries(
    opt_hits: Sequence[OpticBlankRecallHit],
    opt_imap: Dict[str, OpticBlankCatalogItem],
    opt_smap: Dict[str, OpticBlankResolvedSignal],
    opt_limit: int,
    opt_tol_limit_ppm: Optional[float] = None,
) -> Tuple[List[OpticBlankRankedEntry], List[OpticBlankRejectedTolerance]]:
    # 询盘公差上限硬性门限：实测确认值超限的批次直接剔除，不进入打分与排序
    opt_hit_ids = tuple(h.blank_id for h in opt_hits)
    opt_kept_ids, opt_rejected = opt_apply_tolerance_gate(opt_hit_ids, opt_imap, opt_smap, opt_tol_limit_ppm)
    opt_kept_set = set(opt_kept_ids)
    opt_kept_hits = [h for h in opt_hits if h.blank_id in opt_kept_set]

    opt_sc: List[Tuple[float, OpticBlankCatalogItem, OpticBlankRecallHit, OpticBlankResolvedSignal]] = []
    for opt_hit in opt_kept_hits:
        glass_blank = opt_imap[opt_hit.blank_id]
        opt_sig = opt_smap[opt_hit.blank_id]
        opt_tp = opt_hit.opt_tier * 0.25
        # 近期实测确认的更小公差给予加分（已按时间衰减加权）；目录回退不享受实测加分
        opt_tol_gain = 0.0
        if opt_sig.opt_src_kind == "telemetry_live":
            opt_tol_gain = max(-0.4, min(0.4, -opt_sig.opt_zscore * 0.15)) * float(opt_sig.opt_decay)
        opt_val = (
            (opt_hit.opt_rrf * 32.0)
            + (glass_blank.opt_base_score * 1.2)
            + opt_tol_gain
            - opt_tp
        )
        opt_sc.append((opt_val, glass_blank, opt_hit, opt_sig))

    # 排序键：总分降序 → 同分时实测确认优先于目录回退 → 所用公差值升序（更小公差排前）→ 料号稳定兜底
    opt_sc.sort(
        key=lambda r: (
            -r[0],
            0 if r[3].opt_src_kind == "telemetry_live" else 1,
            r[3].opt_canon_val,
            r[1].blank_id,
        )
    )
    opt_prs = opt_stable_softmax([r[0] for r in opt_sc], opt_temp=1.0)
    opt_res: List[OpticBlankRankedEntry] = []
    for opt_idx, (opt_val, glass_blank, opt_hit, opt_sig) in enumerate(opt_sc[:opt_limit]):
        opt_rsn = "OPT_RELAXED_RANKED" if opt_hit.opt_tier > 0 else "OPT_DIRECT_RANKED"
        opt_basis: OpticBlankToleranceBasis = opt_build_tolerance_basis(
            glass_blank, opt_sig, opt_tol_limit_ppm
        )
        opt_res.append(
            OpticBlankRankedEntry(
                blank_id=glass_blank.blank_id,
                blank_title=glass_blank.blank_title,
                glass_series=glass_blank.glass_series,
                opt_score=opt_val,
                opt_prob=opt_prs[opt_idx],
                opt_sig_val=opt_sig.opt_canon_val,
                opt_sig_src=opt_sig.opt_src_kind,
                opt_fb_reason=opt_sig.opt_fb_reason,
                opt_dec_reason=opt_rsn,
                opt_tol_basis=opt_basis,
                opt_pending_recheck=opt_sig.opt_pending_reading,
            )
        )
    return opt_res, list(opt_rejected)


