import hashlib
import math
from typing import Dict, List, Sequence, Tuple

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.crosslang_recall.contracts import OpticBlankRecallHit
from opticglass.melt_batch_metrics.contracts import OpticBlankResolvedSignal
from opticglass.prism_ranker.contracts import OpticBlankRankedEntry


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
) -> List[OpticBlankRankedEntry]:
    opt_sc: List[Tuple[float, OpticBlankCatalogItem, OpticBlankRecallHit, OpticBlankResolvedSignal]] = []
    for opt_hit in opt_hits:
        glass_blank = opt_imap[opt_hit.blank_id]
        opt_sig = opt_smap[opt_hit.blank_id]
        opt_tp = opt_hit.opt_tier * 0.25
        opt_val = (opt_hit.opt_rrf * 32.0) + (glass_blank.opt_base_score * 1.2) + max(-0.4, min(0.4, opt_sig.opt_zscore * 0.15)) - opt_tp
        opt_sc.append((opt_val, glass_blank, opt_hit, opt_sig))
    opt_sc.sort(key=lambda r: (-r[0], r[1].blank_id))
    opt_prs = opt_stable_softmax([r[0] for r in opt_sc], opt_temp=1.0)
    opt_res: List[OpticBlankRankedEntry] = []
    for opt_idx, (opt_val, glass_blank, opt_hit, opt_sig) in enumerate(opt_sc[:opt_limit]):
        opt_rsn = "OPT_RELAXED_RANKED" if opt_hit.opt_tier > 0 else "OPT_DIRECT_RANKED"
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
            )
        )
    return opt_res

