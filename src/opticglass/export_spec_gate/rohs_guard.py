from typing import Dict, List, Optional, Sequence, Tuple

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.export_spec_gate.contracts import (
    OpticBlankAccessGrant,
    OpticBlankGateDecision,
    OpticBlankRestrictionRule,
)


def opt_in_half_open(opt_at: str, opt_start: str, opt_end: str) -> bool:
    return opt_start <= opt_at < opt_end


def opt_verify_user_acl(
    glass_blank: OpticBlankCatalogItem,
    opt_grant: Optional[OpticBlankAccessGrant],
    opt_at: str,
) -> Optional[str]:
    if opt_grant is not None and opt_grant.opt_revoked:
        return "OPT_OPERATOR_SUSPENDED"
    return None


def opt_evaluate_visibility(
    glass_blanks: Sequence[OpticBlankCatalogItem],
    opt_rules: Sequence[OpticBlankRestrictionRule],
    opt_at: str,
    opt_grant: Optional[OpticBlankAccessGrant] = None,
) -> Tuple[List[str], List[OpticBlankGateDecision], bool, str]:
    opt_by_id: Dict[str, List[OpticBlankRestrictionRule]] = {}
    for opt_rule in opt_rules:
        opt_by_id.setdefault(opt_rule.blank_id, []).append(opt_rule)

    opt_vis: List[str] = []
    opt_blk: List[OpticBlankGateDecision] = []

    for glass_blank in sorted(glass_blanks, key=lambda x: x.blank_id):
        opt_irules = sorted(opt_by_id.get(glass_blank.blank_id, []), key=lambda r: (r.opt_win_start, r.opt_block_reason))
        opt_hit_reason: Optional[str] = None
        for opt_rule in opt_irules:
            if opt_rule.opt_is_blocked and opt_in_half_open(opt_at, opt_rule.opt_win_start, opt_rule.opt_win_end):
                opt_hit_reason = opt_rule.opt_block_reason
                break
        if opt_hit_reason is not None:
            opt_blk.append(OpticBlankGateDecision(glass_blank.blank_id, False, opt_hit_reason))
            continue

        if not opt_in_half_open(opt_at, glass_blank.opt_win_start, glass_blank.opt_win_end):
            opt_blk.append(OpticBlankGateDecision(glass_blank.blank_id, False, "OPT_OUTSIDE_EFFECTIVE_WINDOW"))
            continue

        opt_acl_err = opt_verify_user_acl(glass_blank, opt_grant, opt_at)
        if opt_acl_err is not None:
            opt_blk.append(OpticBlankGateDecision(glass_blank.blank_id, False, opt_acl_err))
            continue

        opt_vis.append(glass_blank.blank_id)

    if not glass_blanks:
        return [], opt_blk, False, "OPT_CORPUS_EMPTY"
    if not opt_vis:
        opt_top = opt_blk[0].opt_block_reason if opt_blk else "OPT_ALL_MASKED"
        return [], opt_blk, True, opt_top
    return opt_vis, opt_blk, False, ""
