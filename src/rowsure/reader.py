"""Structured Patram record adapter for Phase 1 qualification and future inference."""

import json
from pathlib import Path

from rowsure.contracts import Fault, Read, ReadCell, TokenScore
from rowsure.adapters import amount, column_key, label_key
from rowsure.patram import ask


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def parse_structured(raw, *, hit_cap=False):
    if hit_cap or not isinstance(raw, str) or not raw.strip():
        raise ValueError("truncated or empty output")
    text = raw.strip()
    fenced = text.startswith("```") and text.endswith("```")
    if fenced:
        first, _, rest = text.partition("\n")
        if first not in ("```", "```json"):
            raise ValueError("unexpected code fence")
        text = rest[:-3].strip()
    parsed = json.loads(text, object_pairs_hook=_unique_pairs)
    allowed = {"status", "title", "row", "column", "basis", "currency", "cells", "primary"}
    required = allowed - {"column"}
    if (
        not isinstance(parsed, dict)
        or not required <= parsed.keys()
        or not parsed.keys() <= allowed
    ):
        raise ValueError("unexpected structured fields")
    if parsed["status"] not in ("ok", "absent", "unclear", "conflict", "ambiguous"):
        raise ValueError("unknown reader status")
    if not isinstance(parsed["cells"], list) or len(parsed["cells"]) > 16:
        raise ValueError("expected a bounded cell list")
    for field in ("title", "column", "row", "basis", "currency", "primary"):
        value = parsed.get(field)
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("invalid structured text")
    if parsed["status"] == "ok" and not parsed["cells"]:
        raise ValueError("empty row")
    if parsed["status"] != "ok" and parsed["primary"] is not None:
        raise ValueError("contradictory status")
    parsed["cells"] = [ReadCell.model_validate(c) for c in parsed["cells"]]
    if any(
        v is not None and not v.strip() for c in parsed["cells"] for v in (c.column, c.raw, c.note)
    ):
        raise ValueError("use null for missing text")
    return parsed, fenced


def recover_primary(request, read):
    """Recover a missing value in memory from one unambiguous structured candidate."""
    if read.status != "ok" or read.fault or read.hit_cap or amount(request.adapter, read.primary) is not None:
        return read
    if request.row and label_key(read.row) != label_key(request.row):
        return read
    numeric = [cell for cell in read.cells if amount(request.adapter, cell.raw) is not None]
    if request.mode == "common":
        if (len(numeric) != len(read.cells)
                or len({column_key(c.column) for c in numeric if c.column}) < 2
                or len({amount(request.adapter, c.raw) for c in numeric}) != 1):
            return read
        candidates = numeric
    else:
        column = column_key(request.column or read.column)
        if request.column and read.column and column != column_key(read.column):
            return read
        matching = [c for c in read.cells if column and column == column_key(c.column)]
        if len(matching) > 1:
            return read
        candidates = [c for c in matching if c in numeric]
        if not matching and len(numeric) == 1 and (not column or not numeric[0].column):
            candidates = numeric
        if len(candidates) != 1:
            return read
        candidate_amount = amount(request.adapter, candidates[0].raw)
        if any(not label_key(c.column) and amount(request.adapter, c.raw) != candidate_amount for c in numeric):
            return read
    if any(c.note or c.scale_text or c.sign for c in candidates):
        return read
    return read.model_copy(update={"primary": candidates[0].raw})


class PatramReader:
    def __init__(self, processor, model, *, prompt_dir="prompts", cap=512, block="block_json", ask_fn=None):
        self.processor = processor
        self.model = model
        self.prompt_dir = Path(prompt_dir)
        if block not in ("block_json", "block_table"):
            raise ValueError("unknown prompt")
        self.block = block
        self.cap = cap
        self.ask_fn = ask_fn or ask

    def read(self, page, request, arm):
        from PIL import Image

        meta = dict(
            run_id=request.run_id,
            page_hash=request.page_hash,
            arm=arm,
            request_id=request.request_id,
            origin="model",
            prompt_id="direct" if arm == "B0" else self.block,
        )
        task = request.model_dump(
            include={
                "mode",
                "table_title",
                "programme",
                "row",
                "column",
                "basis",
                "currency",
                "question",
            }
        )
        if arm == "B0":
            if request.question:
                prompt = request.question
            elif request.mode == "common":
                prompt = (
                    f'In "{request.table_title}", what single {request.currency} amount for '
                    f'"{request.row}" is shared by every {request.basis} plan? '
                    "Return just the printed number if all columns agree in amount and period. "
                    "Return ABSENT for a missing row or UNCLEAR for a blank, conflict or uncertainty."
                )
            else:
                prompt = (self.prompt_dir / "direct.txt").read_text(encoding="utf8").format(**task)
        else:
            prompt = (
                (self.prompt_dir / f"{self.block}.txt")
                .read_text(encoding="utf8")
                .replace("{task_json}", json.dumps(task, ensure_ascii=False))
            )
        captured = {}
        try:
            with Image.open(page.image_path) as image:
                result = self.ask_fn(self.processor, self.model, image, prompt, self.cap)
            captured = {
                k: result[k]
                for k in ("raw_text", "hit_cap", "n_in_tokens", "n_out_tokens", "elapsed_seconds")
            }
            captured["token_scores"] = [
                TokenScore.model_validate(s) for s in result["token_scores"]
            ]
            if result["fault"] or result["hit_cap"] or not result["raw_text"].strip():
                return Read(
                    **meta,
                    **captured,
                    status="fault",
                    fault=Fault(
                        code=result["fault"] or ("TOKEN_CAP" if result["hit_cap"] else "EMPTY_TEXT")
                    ),
                )
            if arm == "B0":
                raw = result["raw_text"].strip()
                if raw.casefold() in {"absent", "not found", "not on page"}:
                    return Read(**meta, **captured, status="absent", native_abstain=True)
                return Read(**meta, **captured, status="ok", primary=raw)
            parsed, fenced = parse_structured(result["raw_text"])
            read = Read(
                **meta,
                **captured,
                **parsed,
                fence_stripped=fenced,
                native_abstain=parsed["status"] == "absent",
            )
            return recover_primary(request, read)
        except Exception as exc:
            return Read(
                **meta,
                **captured,
                status="fault",
                fault=Fault(
                    code="PARSE_FAULT" if "raw_text" in captured else "READ_FAULT",
                    detail=str(exc)[:300],
                ),
            )
