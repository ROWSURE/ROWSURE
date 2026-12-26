"""Summarize only decision metadata. Never export document or reader text."""

import json
from pathlib import Path

DEST = Path(__file__).resolve().parents[2] / "release/post_freeze/candidate_dev"


def percent(value):
    return "—" if value is None else f"{value * 100:.2f}%"


def main():
    data = json.loads((DEST / "metrics.json").read_bytes())
    selection = data["selection"]
    eligible = [
        p
        for p, m in selection.items()
        if m["safety"] and m["verified_gain"] > 0 and data["nested_and_unchanged"]
    ]
    chosen = max(eligible, key=lambda p: selection[p]["verified_gain"], default="none")
    lines = [
        "# Candidate development replay",
        "Local CPU replay with zero new model calls. The two development splits determine selection. The previously opened financial benchmark is a follow-up only.",
        f"Development choice after regression checks **{chosen}**. Frozen S remains the shipped reference. A and B have identical model cost. Ties favour A.",
        "Address matching uses full-page words, grid borders and independent text gaps. A permits a sharper read of an existing leaf. B also accepts a reconstructed stacked path after checking parent and child spans and rereading locally. No automatic absence is inferred. The OCR2 comparator uses B’s layout without the model veto.",
        "Gains and losses count correct answers relative to S on the same IDs. A wrong value or a wrong labelled address counts as wrong. For amount-only controls and the financial benchmark, exact source accuracy is unavailable. A dash means unavailable or undefined. The benchmark requires numeric and printed unit agreement.",
        "The original frozen decisions use the saved witnesses for development and local English OCR on the benchmark. A missing ruled grid prevents candidate release even when the reader proposes a correct value. A hold on the known dollar error does not establish recovery of the currency.",
        "Times in the per-item files cover the combined local comparison, including shared layout work on the first request for each page. They exclude original inference and benchmark OCR extraction. No fresh end-to-end latency or GPU cost per answer was measured.",
    ]
    for split in ("pilot", "calibration", "follow-up"):
        lines.extend(
            [
                f"## {split.title()}",
                "|System|N|A|W|R|Z|A/N|Right/A|W/A|W/N|R/N|Z/N|Source correct / labelled|Gained|Lost|False absences|\n"
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        table = []
        for arm, m in data[split].items():
            src = f"{m['source_correct']}/{m['source_n']}" if m["source_n"] else "—"
            values = [
                arm,
                *[m[k] for k in ("N", "A", "W", "R", "Z")],
                *[
                    percent(m[k])
                    for k in (
                        "coverage",
                        "accuracy",
                        "wrong_accepted",
                        "wrong_total",
                        "review",
                        "abstain",
                    )
                ],
                src,
                len(m["recovered"]),
                len(m["lost"]),
                m["false_absences"],
            ]
            table.append("|" + "|".join(map(str, values)) + "|")
        lines[-1] += "\n" + "\n".join(table)
        for arm, m in data[split].items():
            for name in (
                ["wrong_ids", "recovered", "lost"] if arm in ("A", "B", "OCR2") else ["wrong_ids"]
            ):
                if m[name]:
                    lines.append(
                        f"**{arm} {name.replace('_ids', ' releases')}** "
                        + ", ".join(f"\x60{x}\x60" for x in m[name])
                    )
    u = data["calibration_uncertainty"]
    lo, hi = u["paired"]["B"]["delta_vs_S_95"]
    lines.extend(
        [
            "## Limits",
            f"The paired 95% percentile interval for B minus S correct yield is {100 * lo:+.2f} to {100 * hi:+.2f} percentage points over {u['institution_domains']} institution domains. It uses 10,000 draws with seed 7301. Templates are shared. Leave-one-domain-out changes and illustrative zero-error upper bounds are in metrics.json.",
            "The three wrong-notice checks use injected reads and real OCR. They are code checks only. The matching positive control guards against rejecting every notice.",
            "Run from the repository root with the private Round 2 inputs, original worker pages, benchmark ZIP, labels, saved reads and English tessdata available.",
            "~~~sh\npython -B -m post_freeze.candidate.replay\npython -B -m post_freeze.candidate.notice_tests\npython -B -m post_freeze.candidate.report\npython -B -m post_freeze.multilingual.eval_multilingual\npython -B -m pytest -q post_freeze/candidate post_freeze/multilingual\n~~~",
        ]
    )
    (DEST / "README.md").write_text("\n\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
