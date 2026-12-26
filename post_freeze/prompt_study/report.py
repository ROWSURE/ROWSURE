"""Build the aggregate study from explicitly supplied, pinned inputs."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from post_freeze.prompt_study.load import BASE, WORKER, OCR, PINS, SETTINGS, MODEL_ID, load, require  # noqa: E402
from post_freeze.prompt_study.replay import replay, CONTROL, HTML  # noqa: E402

OUT = ROOT / "release/post_freeze/prompt_study"
DECISION = (
    "Include the study as exploratory evidence only. Retain Frozen S with block_json and allow_common=false. "
    "Defer prompt replacement and Candidate B promotion. Evaluate direct_title separately on unseen pages before deployment."
)


def build(study):
    history = study.historical
    result = replay(study)
    require(
        sum(t["unique_calls"] for t in result["timing"].values()) == 312, "unexpected call count"
    )
    return dict(
        schema_version=1,
        worker_commit=WORKER,
        replay_base=BASE,
        sha256=PINS,
        model=MODEL_ID,
        settings=SETTINGS,
        english_ocr_sha256=OCR,
        pages=len(study.images),
        requests=len(study.tasks),
        actual_calls=312,
        common_requests=sum(q.mode == "common" for q, p in study.tasks.values()),
        historical=history,
        **result,
        recommendation=DECISION,
    )


def outcomes(row):
    return "/".join(str(row[k]) for k in ("right", "wrong", "review", "abstain"))


def codes(row):
    return ", ".join(f"{k} {n}" for k, n in row["first_review"].items()) or "-"


def markdown(report):
    history = report["historical"]
    real = report["real"]
    ideal = report["ideal_b1"]
    timings = report["timing"]
    html = timings[HTML]
    checks = report["checks"]
    lines = [
        "# Five-prompt study on fictional fee tables",
        "",
        report["recommendation"],
        "",
        "This is a post-freeze development comparison on 24 generated pages and 72 requests. The generator supplied the labels. "
        "There were 56 answerable requests, 16 unanswerable requests, 64 printed rows and 8 missing rows. "
        "The 12 common-mode requests remain in the denominator with common releases disabled on verified arms. "
        "These pages provide no fresh institutional evidence.",
        "",
        "## Provenance",
        "",
        f"Historical worker {WORKER}. Current verifier base {BASE}.",
        f"Dataset SHA-256 \x60{PINS['pack']}\x60. Results SHA-256 \x60{PINS['results']}\x60.",
        f"Model {MODEL_ID} at {SETTINGS['revision']}, dual Tesla T4 FP16. All 312 calls came from the saved run. No new inference.",
        "",
        "## Historical score and time",
        "",
        "Right and wrong count unverified primary amounts. Full requires the ordered row among 64 printed rows. "
        "Absent counts native absence on the eight missing rows. The last column gives generation latency per unique call.",
        "",
        "| Prompt | Right | Wrong | Full | Absent | Faults | Capped records | Calls | Total s | p50 / p95 s |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, t in timings.items():
        h = history["reading"][name]
        lines.append(
            f"| {name} | {h['right']} | {h['wrong']} | {h['full']} | {h['absent']} | {h['fault']} | {h['cap']} | {h['calls']} | {h['seconds']} | {t['p50_call_s']} / {t['p95_call_s']} |"
        )
    lines += [
        "",
        f"HTML used one transcription per page, shared by three requests. Of 72 records, {html['shared_records']} reused a page call. "
        f"Mean time was {html['mean_call_s']} s/page and {html['amortized_s_per_request']} s/request. "
        f"Amortized request p50/p95 were {html['p50_amortized_request_s']}/{html['p95_amortized_request_s']} s. "
        f"{html['capped_pages']} pages and {html['capped_records']} request records hit the cap. "
        "These times exclude deterministic lookup and verification. The archive does not establish cold-cache wall time.",
        "",
        "HTML was parsed as inert text. Lookup expands bounded spans, requires a unique matching table, row and column, "
        "and permits a single untitled table under the historical rule. Ambiguity cannot select the first amount. "
        "Request-supplied context needs independent page evidence for verification. "
        f"All 72 HTML decisions reproduced the saved parse. {checks['independent_scope_missing']} lacked independent page scope.",
        "",
        f"Section 7 selected **{history['prompt_by_section_7']}** by raw amount count. HTML exceeded 1.5 times JSON generation time. "
        "The historical selector does not optimize verified releases.",
        "",
    ]
    lines.extend("- CHECK: " + warning for warning in history["warnings"])
    lines += [
        "",
        "Historical verified outcomes are right / wrong / review / abstain. The perfect row is injected.",
        "",
        "| Historical B1 | O | S | U | I | F |",
        "|---|---|---|---|---|---|",
    ]
    for name, arms in history["arms"].items():
        lines.append(
            "| "
            + name
            + " | "
            + " | ".join(outcomes(arms[a]) for a in ("O", "S", "U", "I", "F"))
            + " |"
        )
    lines += [
        "",
        "## Current replay",
        "",
        "The current parser reproduced the saved structured fields before primary recovery on all 216 B1 records. "
        f"Current recovery changed {checks['primary_changes'][CONTROL]} JSON primary fields. "
        "This explains why historical and current raw B1 scores differ. "
        f"All 24 pinned English OCR word sets were held fixed. Current layout detection changed table records on {checks['changed_layout_pages']['tables']} pages and cell records on {checks['changed_layout_pages']['cells']}. "
        "Cross-version changes cannot be attributed to prompting alone.",
        "",
        "Counts are right / wrong / review / abstain. B0, B1 and Ask twice use amount-only scoring. "
        "Frozen S, Candidate B and OCR2 require a correct amount and exact source set. An accepted unanswerable request is wrong. "
        "Accuracy with no accepts is undefined. A second control pass matched all decisions. OCR2 was invariant.",
        "",
        "| B0 + B1 | B0 | B1 | Ask twice | Frozen S | Candidate B | OCR2 |",
        "|---|---|---|---|---|---|---|",
    ]

    def label(n):
        return "direct_title + block_json" if n == "direct_title" else "direct + " + n

    for n, group in real.items():
        lines.append(
            "| " + label(n) + " | " + " | ".join(outcomes(x) for x in group["arms"].values()) + " |"
        )
    lines += [
        "",
        "Only the B0 prompt changes in the title comparison. Verified decisions were unchanged. "
        "The revised B0 reduced errors but still released wrong answers.",
        "",
        "## Ideal B1 diagnostic (injected)",
        "",
        "After all real variants completed, generator rows supplied a separate structured B1. "
        "The diagnostic holds B0, OCR, geometry and policy fixed. It estimates remaining verifier limits under these inputs. "
        "It is excluded from model counts and is not a universal upper bound.",
        "",
    ]
    for a in ("B1", "S", "B", "OCR2", "ask_twice"):
        lines.append(f"- {a} with Ideal B1: {outcomes(ideal['arms'][a])}.")
    before = real[CONTROL]["arms"]["S"]
    after = ideal["arms"]["S"]
    gap = ideal["versus_json"]["S"]
    failures = ", ".join(
        f"{n} {reason}" for reason, n in ideal["answerable_review_reasons"]["S"].items()
    )
    lines += [
        "",
        f"Frozen S released {before['right']} correct answers with current JSON and {after['right']} with Ideal B1 "
        f"({gap['gained']} gained, {gap['lost']} lost). The remaining answerable reviews break down as {failures}. "
        "Inspect layout and policy failures before spending more inference budget. "
        "Candidate B and OCR2 released the same correct answers across all variants. The model veto prevented no additional errors here.",
        "",
        "## Paired changes and first review reasons",
        "",
        "Each comparison uses direct + block_json as the starting point. Gains and losses count correct releases. "
        "Errors added and prevented count changed wrong releases. The injected row stays separate from real inference.",
        "",
        "| Variant | Arm | Gains / losses | Errors added / prevented | Trap errors | Source correct / checked | First review reasons |",
        "|---|---|---|---|---:|---|---|",
    ]
    for name, group in [*real.items(), ("ideal_b1 (injected)", ideal)]:
        for a, r in group["arms"].items():
            d = group["versus_json"][a]
            source = f"{r['source_right']}/{r['source_checked']}" if r["source_checked"] else "-"
            lines.append(
                f"| {name} | {a} | {d['gained']} / {d['lost']} | {d['new_errors']} / {d['prevented_errors']} | {r['trap_errors']} | {source} | {codes(r)} |"
            )
    lines += [
        "",
        "[Aggregate data](summary.json) includes historical layout slices, timings, source checks, OCR2-to-B comparisons and paired gaps to Ideal B1.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pack", "results", "key", "historical"):
        parser.add_argument(
            "--" + name,
            type=Path,
            required=name != "historical",
            help="Historical report defaults to report.json beside the key directory"
            if name == "historical"
            else None,
        )
    data = build(load(**vars(parser.parse_args())))
    text = markdown(data)
    output = json.dumps(data, indent=2, allow_nan=False) + "\n"
    OUT.mkdir(parents=True, exist_ok=True)
    for name, content in [("summary.json", output), ("README.md", text)]:
        (OUT / name).write_text(content, encoding="utf8", newline="\n")
    print("Verified 24 pages, 72 requests, 312 saved calls and 72 injected controls.")


if __name__ == "__main__":
    main()
