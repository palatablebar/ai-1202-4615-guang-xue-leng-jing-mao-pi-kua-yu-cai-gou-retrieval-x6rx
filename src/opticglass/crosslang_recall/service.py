from typing import Sequence

from opticglass.multilingual_terms.contracts import OpticBlankParsedQuery
from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.export_spec_gate.contracts import OpticBlankVisibilitySnapshot
from opticglass.crosslang_recall.contracts import OpticBlankRecallResult
from opticglass.crosslang_recall.bilingual_index import opt_execute_recall


class OpticBlankRecallService:
    def retrieve_opt_candidates(
        self,
        opt_parsed: OpticBlankParsedQuery,
        glass_blanks: Sequence[OpticBlankCatalogItem],
        opt_vis: OpticBlankVisibilitySnapshot,
        opt_tzone: str = "",
        opt_bscale: float = 1.0,
        opt_sscale: float = 1.0,
    ) -> OpticBlankRecallResult:
        opt_vset = set(opt_vis.opt_visible_ids)
        opt_vitems = [it for it in glass_blanks if it.blank_id in opt_vset]
        return opt_execute_recall(
            opt_vis_items=opt_vitems,
            opt_qterms=opt_parsed.opt_terms,
            opt_tzone=opt_tzone,
            opt_all_masked=opt_vis.opt_all_masked,
            opt_mreason=opt_vis.opt_mask_reason,
            opt_bscale=opt_bscale,
            opt_sscale=opt_sscale,
        )
