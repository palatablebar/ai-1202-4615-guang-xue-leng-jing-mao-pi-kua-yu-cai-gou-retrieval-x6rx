import re
import unicodedata
from typing import Dict, List, Sequence, Tuple

from opticglass.multilingual_terms.contracts import (
    OpticBlankOverlapWarning,
    OpticBlankTermRule,
    OpticBlankTokenSpan,
)

_OPT_TOKEN_RE = re.compile(r"[0-9a-zA-Z\u4e00-\u9fff][0-9a-zA-Z\u4e00-\u9fff._/-]*")


def opt_project_nfkc_offsets(blank_query: str) -> Tuple[List[Tuple[int, int]], str, List[str]]:
    opt_spans: List[Tuple[int, int]] = []
    opt_chars: List[str] = []
    opt_pos = 0
    opt_len = len(blank_query)
    while opt_pos < opt_len:
        opt_end = opt_pos + 1
        while opt_end < opt_len and unicodedata.combining(blank_query[opt_end]):
            opt_end += 1
        opt_cluster = blank_query[opt_pos:opt_end]
        opt_nfkc = unicodedata.normalize("NFKC", opt_cluster)
        opt_bare = "".join(ch for ch in opt_nfkc if not unicodedata.combining(ch))
        opt_low = opt_bare.lower()
        for opt_ch in opt_low:
            opt_chars.append(opt_ch)
            opt_spans.append((opt_pos, opt_end))
        opt_pos = opt_end
    return opt_spans, "".join(opt_chars), opt_chars


def opt_detect_rule_overlaps(opt_rules: Sequence[OpticBlankTermRule]) -> List[OpticBlankOverlapWarning]:
    opt_grouped: Dict[str, List[OpticBlankTermRule]] = {}
    for opt_rule in opt_rules:
        _, opt_k, _ = opt_project_nfkc_offsets(opt_rule.opt_alias_src)
        opt_grouped.setdefault(opt_k.strip(), []).append(opt_rule)
    opt_warns: List[OpticBlankOverlapWarning] = []
    for opt_src in sorted(opt_grouped):
        opt_ord = sorted(opt_grouped[opt_src], key=lambda r: (r.opt_eff_start, r.opt_eff_end, r.opt_rule_id))
        for opt_i in range(len(opt_ord)):
            opt_l = opt_ord[opt_i]
            for opt_j in range(opt_i + 1, len(opt_ord)):
                opt_r = opt_ord[opt_j]
                if opt_r.opt_eff_start < opt_l.opt_eff_end and opt_l.opt_eff_start < opt_r.opt_eff_end:
                    if opt_l.opt_canon_dst != opt_r.opt_canon_dst:
                        opt_warns.append(
                            OpticBlankOverlapWarning(
                                opt_alias_src=opt_src,
                                opt_first_rule=opt_l.opt_rule_id,
                                opt_second_rule=opt_r.opt_rule_id,
                                opt_ov_start=max(opt_l.opt_eff_start, opt_r.opt_eff_start),
                                opt_ov_end=min(opt_l.opt_eff_end, opt_r.opt_eff_end),
                            )
                        )
    return opt_warns


def opt_build_equivalence_classes(opt_rules: Sequence[OpticBlankTermRule]) -> Dict[str, Tuple[str, ...]]:
    opt_parent: Dict[str, str] = {}

    def opt_find(opt_node: str) -> str:
        while opt_parent[opt_node] != opt_node:
            opt_parent[opt_node] = opt_parent[opt_parent[opt_node]]
            opt_node = opt_parent[opt_node]
        return opt_node

    def opt_unite(opt_a: str, opt_b: str) -> None:
        opt_parent.setdefault(opt_a, opt_a)
        opt_parent.setdefault(opt_b, opt_b)
        opt_ra, opt_rb = opt_find(opt_a), opt_find(opt_b)
        if opt_ra != opt_rb:
            if opt_ra < opt_rb:
                opt_parent[opt_rb] = opt_ra
            else:
                opt_parent[opt_ra] = opt_rb

    for opt_rule in sorted(opt_rules, key=lambda r: r.opt_rule_id):
        _, opt_sn, _ = opt_project_nfkc_offsets(opt_rule.opt_alias_src)
        _, opt_cn, _ = opt_project_nfkc_offsets(opt_rule.opt_canon_dst)
        opt_sc, opt_cc = opt_sn.strip(), opt_cn.strip()
        if opt_sc and opt_cc:
            opt_unite(opt_sc, opt_cc)
            if opt_rule.opt_equiv_grp:
                opt_unite(opt_rule.opt_equiv_grp.lower(), opt_cc)

    opt_buckets: Dict[str, List[str]] = {}
    for opt_node in sorted(opt_parent):
        opt_buckets.setdefault(opt_find(opt_node), []).append(opt_node)
    opt_classes: Dict[str, Tuple[str, ...]] = {}
    for opt_members in opt_buckets.values():
        opt_sorted_m = tuple(sorted(set(opt_members)))
        opt_classes[opt_sorted_m[0]] = opt_sorted_m
    return opt_classes


def opt_select_best_rules(opt_rules: Sequence[OpticBlankTermRule], opt_at: str) -> Dict[str, OpticBlankTermRule]:
    opt_active: Dict[str, List[OpticBlankTermRule]] = {}
    for opt_rule in opt_rules:
        if opt_rule.opt_eff_start <= opt_at < opt_rule.opt_eff_end:
            _, opt_ns, _ = opt_project_nfkc_offsets(opt_rule.opt_alias_src)
            opt_key = opt_ns.strip()
            if opt_key:
                opt_active.setdefault(opt_key, []).append(opt_rule)
    opt_chosen: Dict[str, OpticBlankTermRule] = {}
    for opt_key, opt_cands in opt_active.items():
        opt_ranked = sorted(opt_cands, key=lambda r: (-r.opt_rule_prio, r.opt_rule_id))
        opt_chosen[opt_key] = opt_ranked[0]
    return opt_chosen


def opt_rewrite_with_spans(
    blank_query: str,
    opt_active_map: Dict[str, OpticBlankTermRule],
) -> Tuple[str, str, List[OpticBlankTokenSpan], List[str]]:
    opt_cspans, opt_norm_txt, _ = opt_project_nfkc_offsets(blank_query)
    opt_tok_spans: List[OpticBlankTokenSpan] = []
    opt_parts: List[str] = []
    opt_exp: List[str] = []
    opt_seen = set()

    for opt_m in _OPT_TOKEN_RE.finditer(opt_norm_txt):
        opt_ns, opt_ne = opt_m.start(), opt_m.end()
        if opt_ns >= len(opt_cspans) or opt_ne - 1 >= len(opt_cspans):
            continue
        opt_os = opt_cspans[opt_ns][0]
        opt_oe = opt_cspans[opt_ne - 1][1]
        opt_surf = blank_query[opt_os:opt_oe]
        opt_tn = opt_m.group(0)
        opt_hit_rule = opt_active_map.get(opt_tn)
        if opt_hit_rule is None:
            for opt_sk in sorted(opt_active_map, key=lambda k: (-len(k), k)):
                if opt_sk in opt_tn:
                    opt_hit_rule = opt_active_map[opt_sk]
                    break
        if opt_hit_rule is not None:
            _, opt_cn, _ = opt_project_nfkc_offsets(opt_hit_rule.opt_canon_dst)
            opt_rw = opt_cn.strip()
            opt_rid = opt_hit_rule.opt_rule_id
        else:
            opt_rw = opt_tn
            opt_rid = ""
        opt_tok_spans.append(
            OpticBlankTokenSpan(
                opt_surface=opt_surf,
                opt_normalized=opt_tn,
                opt_orig_start=opt_os,
                opt_orig_end=opt_oe,
                opt_rewritten=opt_rw,
                opt_rule_id=opt_rid,
            )
        )
        opt_parts.append(opt_rw)
        for opt_w in opt_rw.split():
            if opt_w and opt_w not in opt_seen:
                opt_seen.add(opt_w)
                opt_exp.append(opt_w)
        if opt_tn and opt_tn not in opt_seen:
            opt_seen.add(opt_tn)
            opt_exp.append(opt_tn)

    return opt_norm_txt, " ".join(opt_parts), opt_tok_spans, opt_exp


def opt_merge_dialog_context(opt_cur_terms: List[str], opt_history: List[str]) -> Tuple[str, ...]:
    opt_extra: List[str] = []
    for opt_hint in opt_history[:2]:
        opt_clean = opt_hint.strip()
        if opt_clean and opt_clean not in opt_cur_terms:
            opt_extra.append(opt_clean)
    return tuple(opt_extra)

