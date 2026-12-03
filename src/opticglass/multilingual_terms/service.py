import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from opticglass.multilingual_terms.contracts import OpticBlankParsedQuery, OpticBlankTermRule
from opticglass.multilingual_terms.cross_glossary import (
    opt_build_equivalence_classes,
    opt_detect_rule_overlaps,
    opt_merge_dialog_context,
    opt_rewrite_with_spans,
    opt_select_best_rules,
)


class OpticBlankLexiconService:
    def __init__(self, opt_conn: sqlite3.Connection) -> None:
        self._opt_conn = opt_conn

    def current_opt_lex_gen(self) -> int:
        opt_row = self._opt_conn.execute(
            "SELECT opt_generation FROM opt_edition_ledger WHERE opt_domain_slot = ?",
            ("lexicon",),
        ).fetchone()
        return int(opt_row[0]) if opt_row else 1

    def list_opt_rules(self) -> List[OpticBlankTermRule]:
        opt_rows = self._opt_conn.execute(
            "SELECT opt_rule_id, opt_alias_src, opt_canon_dst, opt_rule_prio, opt_equiv_grp, opt_eff_start, opt_eff_end "
            "FROM opt_lexicon_rules ORDER BY opt_rule_prio DESC, opt_rule_id ASC"
        ).fetchall()
        return [
            OpticBlankTermRule(
                opt_rule_id=r[0],
                opt_alias_src=r[1],
                opt_canon_dst=r[2],
                opt_rule_prio=int(r[3]),
                opt_equiv_grp=r[4],
                opt_eff_start=r[5],
                opt_eff_end=r[6],
            )
            for r in opt_rows
        ]

    def upsert_opt_rule(self, opt_payload: Dict[str, Any], opt_at: str) -> Dict[str, Any]:
        opt_rid = str(opt_payload.get("rule_id", "")).strip()
        opt_src = str(opt_payload.get("source", opt_payload.get("source_phrase", ""))).strip()
        opt_dst = str(opt_payload.get("canonical", opt_payload.get("canonical_phrase", ""))).strip()
        if not opt_rid or not opt_src or not opt_dst:
            raise ValueError("OPT_INVALID_LEXICON_RULE")
        opt_prio = int(opt_payload.get("priority", 10))
        opt_grp = str(opt_payload.get("equiv_group", "")).strip()
        opt_es = str(opt_payload.get("eff_start", "2026-01-01T00:00:00Z")).strip()
        opt_ee = str(opt_payload.get("eff_end", "2027-01-01T00:00:00Z")).strip()
        if opt_ee <= opt_es:
            raise ValueError("OPT_INVALID_EFFECTIVE_WINDOW")
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT INTO opt_lexicon_rules "
                "(opt_rule_id, opt_alias_src, opt_canon_dst, opt_rule_prio, opt_equiv_grp, opt_eff_start, opt_eff_end) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(opt_rule_id) DO UPDATE SET "
                "opt_alias_src=excluded.opt_alias_src, opt_canon_dst=excluded.opt_canon_dst, "
                "opt_rule_prio=excluded.opt_rule_prio, opt_equiv_grp=excluded.opt_equiv_grp, "
                "opt_eff_start=excluded.opt_eff_start, opt_eff_end=excluded.opt_eff_end",
                (opt_rid, opt_src, opt_dst, opt_prio, opt_grp, opt_es, opt_ee),
            )
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = opt_generation + 1, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_at, "lexicon"),
            )
        opt_gen = self.current_opt_lex_gen()
        opt_ovs = opt_detect_rule_overlaps(self.list_opt_rules())
        return {
            "rule_id": opt_rid,
            "lexicon_generation": opt_gen,
            "overlap_count": len(opt_ovs),
            "overlaps": [o.serialize_opt_overlap() for o in opt_ovs],
        }

    def parse_opt_request(
        self,
        blank_query: str,
        opt_at: str,
        opt_history: Optional[Sequence[str]] = None,
    ) -> OpticBlankParsedQuery:
        opt_rules = self.list_opt_rules()
        opt_amap = opt_select_best_rules(opt_rules, opt_at)
        opt_ntxt, opt_rtxt, opt_sp, opt_exp = opt_rewrite_with_spans(blank_query, opt_amap)
        opt_carry = opt_merge_dialog_context(opt_exp, list(opt_history or ()))
        for opt_ct in opt_carry:
            if opt_ct not in opt_exp:
                opt_exp.append(opt_ct)
        opt_eq = opt_build_equivalence_classes(opt_rules)
        opt_ovs = opt_detect_rule_overlaps(opt_rules)
        return OpticBlankParsedQuery(
            blank_query=blank_query,
            opt_norm_query=opt_ntxt,
            opt_rewritten_query=opt_rtxt,
            opt_lex_gen=self.current_opt_lex_gen(),
            opt_spans=tuple(opt_sp),
            opt_terms=tuple(opt_exp),
            opt_equiv_map=opt_eq,
            opt_overlaps=tuple(opt_ovs),
            opt_carryover=opt_carry,
        )
