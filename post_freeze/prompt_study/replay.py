"""Current replay on fixed OCR words. All joins, image bytes and decisions stay in memory."""

from collections import Counter, defaultdict
import re

import cv2
import numpy as np

from .load import PROMPTS, OCR, digest, require
from .diagnose import ideal_b1, ordered, paired, summarize, timing
from .html_lookup import lookup
from post_freeze.candidate.replay import Layout, TESS, POLICY, decisions, score
from post_freeze.candidate.verifier_v2 import years, groups, Result
from rowsure.adapters import context, has, programme_matches, title_key
from rowsure.contracts import ReadCell
from rowsure.locate import detect
from rowsure.reader import parse_structured, recover_primary

CONTROL = "block_json"
HTML = "block_html"
IDEAL = "ideal_b1"
ARMS = ("B0", "B1", "ask_twice", "S", "B", "OCR2")


def independent(q, text, tables=()):
    if (
        not text
        or not context(q, text)
        or re.search(r"[$\u20ac\u00a3]|\b(?:USD|GBP|EUR)\b", text, re.I)
    ):
        return False

    def programmes(s):
        return set(re.findall(r"\b(?:ug|pg)\b", s.lower()))

    # A different programme elsewhere on a page cannot supply the target programme.
    if len(programmes(text)) > 1:
        titles = [
            t.title_text for t in tables if has(title_key(t.title_text), title_key(q.table_title))
        ]
        if (
            len(titles) != 1
            or len(programmes(titles[0])) != 1
            or not programme_matches(titles[0], q.programme)
        ):
            return False
    periods = set(re.findall(r"\b(?:per|each)\s+(semester|month|year)\b", text.lower()))
    if periods and periods != {q.basis}:
        return False
    for parse in (years, groups):
        target = parse(q.table_title or "")
        if target and target != parse(text):
            return False
    return True


def adapt(q, r):
    """Check the saved parse before applying the current primary-recovery rule."""
    require(r.origin == "model" and r.arm == "B1", "real B1 only")
    if r.fault or r.hit_cap:
        return r
    if r.prompt_id == HTML:
        fields, fenced = lookup(r.table_html, q)
        fields["cells"] = [ReadCell.model_validate(c) for c in fields["cells"]]
    else:
        fields, fenced = parse_structured(r.raw_text)
    require(
        fenced == r.fence_stripped and all(getattr(r, k) == v for k, v in fields.items()),
        "saved parse mismatch",
    )
    return recover_primary(q, r)


def evaluate(q, p, w, layout, b0, b1):
    out = decisions(q, p, w, {"B0": b0, "B1": b1}, layout)
    if b1.prompt_id == HTML and not independent(q, w.raw_text, w.tables):
        for arm in ("S", "B"):
            out[arm] = Result(reason="NO_INDEPENDENT_SCOPE")
    for arm in ("S", "B", "OCR2"):
        require(q.mode != "common" or out[arm].status != "ACCEPT", "common-mode release")
    require(all(out[a].reason != "MODULE_FAULT" for a in ARMS), "arm exception")
    return {a: out[a] for a in ARMS}


def replay(study):
    require(
        POLICY["allow_common"] is False and digest((TESS / "eng.traineddata").read_bytes()) == OCR,
        "policy/OCR mismatch",
    )
    pages = defaultdict(list)
    for uid, (q, p) in study.tasks.items():
        pages[p.page_id].append(uid)
    sets = {name: {a: {} for a in ARMS} for name in [*PROMPTS[2:], "direct_title", IDEAL]}
    changes = Counter(tables=0, cells=0)
    recovery = Counter()
    parsed = Counter()
    unresolved = 0

    def save(name, uid, q, out):
        scores = score(q, study.truth[uid]["gold"], out)
        for arm in ARMS:
            sets[name][arm][uid] = scores[arm]

    contexts = {}
    for pid, ids in pages.items():
        data = study.images[pid]
        w = study.witnesses[pid]
        p = study.tasks[ids[0]][1]
        gray = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        tables, cells = detect(gray, w.words)
        changes["tables"] += tables != w.tables
        changes["cells"] += cells != w.cells
        w = w.model_copy(update=dict(tables=tables, cells=cells))
        contexts[pid] = (w, Layout(p, w, TESS, data=data))
        repeat = Layout(p, w, TESS, data=data)
        for uid in ids:
            q, p = study.tasks[uid]
            b0 = study.reads["direct"][uid]
            unresolved += not independent(q, w.raw_text, w.tables)

            def run_pair(direct, structured):
                return evaluate(q, p, w, contexts[pid][1], direct, structured)

            for name in PROMPTS[2:]:
                recorded = study.reads[name][uid]
                b1 = adapt(q, recorded)
                recovery[name] += b1.primary != recorded.primary
                parsed[name] += not b1.fault and not b1.hit_cap
                out = run_pair(b0, b1)
                if name == CONTROL:
                    base = out
                    require(base == evaluate(q, p, w, repeat, b0, b1), "non-deterministic control")
                    title = run_pair(study.reads["direct_title"][uid], b1)
                    require(
                        all(title[a] == base[a] for a in ("S", "B", "OCR2", "B1")),
                        "B0 affected B1-only arms",
                    )
                    save("direct_title", uid, q, title)
                require(
                    out["OCR2"] == base["OCR2"] and out["B0"] == base["B0"],
                    "fixed comparator drift",
                )
                save(name, uid, q, out)
    # No injected records exist until every real variant has completed.
    for uid, (q, p) in study.tasks.items():
        w, layout = contexts[p.page_id]
        ideal = ideal_b1(q, study.truth[uid])
        out = evaluate(q, p, w, layout, study.reads["direct"][uid], ideal.read)
        save(IDEAL, uid, q, out)
        require(sets[IDEAL]["OCR2"][uid] == sets[CONTROL]["OCR2"][uid], "ideal affected OCR2")

    def summary(name):
        arms = sets[name]
        return dict(
            arms={a: summarize(rows, study.truth) for a, rows in arms.items()},
            answerable_missed={
                a: sum(
                    item["gold"]["answerable"] and not arms[a][i]["correct"]
                    for i, item in study.truth.items()
                )
                for a in ARMS
            },
            answerable_review_reasons={
                a: dict(
                    Counter(
                        row["reason"].split("+")[0]
                        for i, row in outcomes.items()
                        if row["status"] == "REVIEW" and study.truth[i]["gold"]["answerable"]
                    )
                )
                for a, outcomes in arms.items()
            },
            versus_json={a: paired(sets[CONTROL][a], rows) for a, rows in arms.items()},
            ocr2_to_candidate=paired(arms["OCR2"], arms["B"]),
        )

    times = {}
    for name, reads in study.reads.items():
        t = timing(list(reads.values()), name == HTML)
        t["status_counts"] = dict(Counter(r.status for r in reads.values()))
        h = study.historical["reading"][name]
        require(
            t["unique_calls"] == h["calls"]
            and t["capped_records"] == h["cap"]
            and sum(ordered(r, study.truth[i]) for i, r in reads.items()) == h["full"],
            "history mismatch",
        )
        times[name] = t
    return dict(
        real={n: summary(n) for n in sets if n != IDEAL},
        ideal_b1=dict(
            injected=True,
            **summary(IDEAL),
            paired_from_real={
                n: {a: paired(sets[n][a], sets[IDEAL][a]) for a in ("B1", "S", "B", "ask_twice")}
                for n in PROMPTS[2:]
            },
        ),
        timing=times,
        checks=dict(
            control_repeat=72,
            ocr2_invariant=True,
            title_invariant=True,
            saved_parse_matches=dict(parsed),
            primary_changes=dict(recovery),
            independent_scope_missing=unresolved,
            changed_layout_pages=dict(changes),
            ocr_words_changed=0,
        ),
    )
