import hashlib
import json
import os
from pathlib import Path
from typing import Dict, List, Sequence

from opticglass.sourcing_receipt.contracts import OpticBlankEditionVector, OpticBlankReceiptCheck


def opt_compute_edition_digest(opt_editions: OpticBlankEditionVector, opt_iids: Sequence[str], opt_outc: str) -> str:
    opt_body = json.dumps(
        {"editions": opt_editions.serialize_opt_editions(), "items": list(opt_iids), "outcome": opt_outc, "pkg": "opticglass"},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(opt_body.encode("utf-8")).hexdigest()[:24]


def opt_build_receipt_id(opt_at: str, blank_query: str, opt_dig: str) -> str:
    opt_seed = f"{opt_at}|{blank_query}|{opt_dig}|SRC"
    return "SRC-" + hashlib.sha256(opt_seed.encode("utf-8")).hexdigest()[:12].upper()


def opt_compare_editions(
    opt_receipt_id: str,
    opt_bound: OpticBlankEditionVector,
    opt_live: OpticBlankEditionVector,
) -> OpticBlankReceiptCheck:
    opt_bm = opt_bound.serialize_opt_editions()
    opt_lm = opt_live.serialize_opt_editions()
    opt_diffs: List[str] = [sl for sl in ("lexicon", "catalog", "restriction", "telemetry") if opt_bm[sl] != opt_lm[sl]]
    if opt_diffs:
        return OpticBlankReceiptCheck(
            opt_receipt_id=opt_receipt_id,
            opt_valid=False,
            opt_block_reason="OPT_STALE_EDITION_MISMATCH",
            opt_mismatched=tuple(opt_diffs),
            opt_bound_ed=opt_bm,
            opt_live_ed=opt_lm,
        )
    return OpticBlankReceiptCheck(
        opt_receipt_id=opt_receipt_id,
        opt_valid=True,
        opt_block_reason="OPT_RECEIPT_VALID",
        opt_mismatched=(),
        opt_bound_ed=opt_bm,
        opt_live_ed=opt_lm,
    )


def opt_atomic_write_json(opt_dst: Path, opt_payload: Dict[str, object]) -> Path:
    opt_dst.parent.mkdir(parents=True, exist_ok=True)
    opt_tmp = opt_dst.with_suffix(opt_dst.suffix + ".tmp")
    opt_tmp.write_text(json.dumps(opt_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(opt_tmp, opt_dst)
    return opt_dst
