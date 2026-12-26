"""Recompute ledger and demo independently of their published copies."""

import argparse
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

from build_demo import (
    ARMS,
    FAULT,
    FIELDS,
    FIN,
    HERO,
    HOLDOUT,
    LOCK,
    NOTICE,
    POST,
    REPORT,
    RERUN,
    TRACE,
    TRUST,
    digest,
    generate,
    holdout,
    metrics,
    read,
    rows,
)

LEDGER = Path("release/claims/06_CLAIMS.csv")
LABEL = dict(pilot="development", calibration="real", phase4="synthetic", FinTabNetQA="post-freeze")
BANNED = (
    "beats the baseline",
    "zero errors on real documents",
    "caught 160 Patram errors",
    "independent holdout",
    "resists prompt injection",
    "risk-coverage curve",
)


def check(ok, message):
    if not ok:
        raise SystemExit("FAIL: " + message)


SPRINT = "Post-Freeze 10-Institution Fresh Holdout (Sprint B)"


def markdown(path, sprint=False):
    before, marker, after = Path(path).read_text(encoding="utf8").partition("## " + SPRINT)
    check(marker, path + " missing Sprint B")
    section = after.split("\n## ", 1)[0] if sprint else before
    return [
        [v.strip() for v in line.strip("|").split("|")]
        for line in section.splitlines()
        if line.startswith("| ")
    ][1:]


def sprint_claims(add):
    run = holdout()
    lock = read(LOCK)
    dataset = "Sprint B"
    table = []
    counts = lock["counts"]
    for field in ("institutions", "requests", "answerable", "traps"):
        add(field, counts[field], LOCK, "counts." + field, dataset)
    check(counts["requests"] == counts["answerable"] + counts["traps"] == 90, "Sprint B size")
    check(len(run["overall"]) == 7, "Sprint B arms")
    for arm, m in run["overall"].items():
        key = f"arms.{arm}.overall."
        n = counts["requests"]
        accepts = m["right"] + m["wrong"]
        check(sum(m[k] for k in FIELDS) == m["n"] == n, arm + " outcomes")
        check(m["coverage"] == accepts / n, arm + " coverage")
        accuracy = m["right"] / accepts if accepts else None
        check(m["accepted_accuracy"] == accuracy, arm + " accuracy")
        check(m["traps"] == counts["traps"] == 30, arm + " traps")
        check(m["trap_catch_rate"] == (30 - m["trap_wrong_accepts"]) / 30, arm + " catch")
        for k in (
            *FIELDS,
            "accepted_accuracy",
            "coverage",
            "trap_wrong_accepts",
            "trap_catch_rate",
        ):
            add(arm + " " + k, "null" if m[k] is None else m[k], HOLDOUT, key + k, dataset)
        table.append(
            [
                arm,
                " / ".join(str(m[k]) for k in FIELDS),
                f"{accuracy:.1%}" if accepts else "—",
                f"{m['coverage']:.1%}",
                str(m["trap_wrong_accepts"]),
            ]
        )
    for arm, reasons in run["reasons"].items():
        for code, n in reasons.items():
            add(arm + " " + code, n, REPORT, "First reason/" + code + "/" + arm, dataset)
    add("input SHA256", run["input_sha256"], HOLDOUT, "input_sha256", dataset)
    add("output SHA256", run["output_sha256"], REPORT, "Kaggle output ZIP SHA-256", dataset)
    add("runtime", run["runtime"], REPORT, "Total call time", dataset)
    add("B1 parse faults", read(HOLDOUT)["reader_faults"], HOLDOUT, "reader_faults", dataset)
    for path in ("README.md", "REPORT.md"):
        check(markdown(path, sprint=True) == table, path + " Sprint B scorecard")
        section = Path(path).read_text(encoding="utf8").split(SPRINT)[1].split("\n## ")[0]
        for value in (
            run["runtime"],
            run["input_sha256"][:8],
            run["output_sha256"][:8],
            "AI-audit-pending-human",
            "allow_common=false",
        ):
            check(value in section, path + " Sprint B " + value)
        for code, n in run["reasons"]["Frozen S"].items():
            check(f"{n} `{code}`" in section, path + " " + code)


def ledger():
    claims = []

    def add(name, value, file, key, dataset, label="post-freeze"):
        claims.append([name, str(value), file, key, dataset, label])

    groups = metrics()
    table = markdown("README.md")
    check(len(table) == len(groups), "README result row count")
    for line, (split, group) in zip(table, groups.items(), strict=True):
        source = FIN if split == "FinTabNetQA" else TRUST
        n = sum(group["S"])
        key = "S" if source == FIN else "counts." + split + ".S"
        add("requests", n, source, key + " sum outcomes", split, LABEL[split])
        add(
            "S coverage",
            f"{sum(group['S'][:2])}/{n}",
            source,
            key + " (right+wrong)/sum outcomes",
            split,
            LABEL[split],
        )
        check(
            line[1:]
            == [str(n)] + [" / ".join(map(str, group[a])) for a in ("B0", "B1", "ask_twice", "S")],
            "README " + split,
        )
        for arm, values in group.items():
            check(sum(values) == n, split + " " + arm)
            for field, value in zip(FIELDS, values, strict=True):
                key = arm + "." + field
                add(
                    arm + " " + field,
                    value,
                    source,
                    key if source == FIN else "counts." + split + "." + key + " (missing=0)",
                    split,
                    "post-freeze" if arm == "ask_twice" else LABEL[split],
                )
    report = []
    for r in rows(ARMS):
        if r["allow_common"] != "False":
            continue
        line = [r["arm"]]
        for split in ("pilot", "calibration"):
            for field in ("accepted", "silent_errors", "reviewed"):
                key = split + "_" + field
                line.append(r[key])
                add(
                    r["arm"] + " " + field,
                    r[key],
                    ARMS,
                    r["arm"] + "/False/" + key,
                    split,
                    LABEL[split],
                )
        report.append(line)
    check(markdown("REPORT.md") == report, "REPORT replay")
    for arm, stats in read("freeze.json")["calibration"].items():
        for field in ("n", "correct", "accepted"):
            add(
                arm + " " + field,
                stats[field],
                "freeze.json",
                f"calibration.{arm}.{field}",
                "combined",
                "development",
            )
    phase = "release/phase4/metrics.csv"
    for row in rows(phase):
        arm = row["arm"]
        if arm in groups["phase4"]:
            wrong = int(row["wrong"])
            check(
                groups["phase4"][arm]
                == [
                    int(row["accepted"]) - wrong,
                    wrong,
                    int(row["reviewed"]),
                    int(row["abstained"]),
                ],
                "Phase 4 " + arm,
            )
        for field in ("accepted", "wrong", "reviewed", "abstained", "coverage", "joint_correct"):
            add(arm + " " + field, row[field], phase, arm + "/" + field, "phase4", "synthetic")
    statistics = "release/phase4/statistics.json"
    stats = read(statistics)
    for field in ("seconds", "seconds_p50", "seconds_p95"):
        add(field, stats[field], statistics, field, "phase4", "synthetic")
    add(
        "parent pages",
        len({r["id"].rsplit("-", 1)[0] for r in rows(TRACE)}),
        TRACE,
        "distinct id without variant",
        "phase4",
        "synthetic",
    )
    add(
        "families",
        stats["b1_vs_s"]["counts"]["families"],
        statistics,
        "b1_vs_s.counts.families",
        "phase4",
        "synthetic",
    )
    gold = "artifacts/phase3/calibration/calibration_verified_labels.csv"
    for name, field in [("pages", "page_hash"), ("institutions", "family_id")]:
        add(
            name,
            len({r[field] for r in rows(gold)}),
            gold,
            "distinct " + field,
            "calibration",
            "real",
        )
    for subset, run in read(RERUN).items():
        for k, v in run.items():
            add(k, len(v) if isinstance(v, list) else v, RERUN, subset + "." + k, "fresh " + subset)
        for key, changes in [("calls", "raw_text_changes"), ("decisions", "decision_changes")]:
            add(
                key + " match ratio",
                f"{run[key] - len(run[changes])}/{run[key]}",
                RERUN,
                f"{subset}.({key} - length({changes}))/{key}",
                "fresh " + subset,
            )
            add(
                "matched " + key,
                run[key] - len(run[changes]),
                RERUN,
                f"{subset}.{key} minus length({subset}.{changes})",
                "fresh " + subset,
            )
    errors = POST + "trust_signals/errors.csv"
    err = rows(errors)
    add("wrong releases", len(err), errors, "row count", "E1")
    add(
        "correct releases",
        sum(groups[s][a][0] for s in ("pilot", "calibration") for a in ("B0", "B1")),
        TRUST,
        "counts.{pilot,calibration}.{B0,B1}.right sum",
        "E1",
    )
    for name, v in read(TRUST)["correct_withheld"].items():
        add(name + " withheld", v, TRUST, "correct_withheld." + name, "E1")
        add(name + " flagged", sum(r[name] == "True" for r in err), errors, name + "=True", "E1")
    for arm, times in read(TRUST)["seconds"].items():
        for key, v in times.items():
            add(arm + " seconds " + key, v, TRUST, f"seconds.{arm}.{key}", "phase4")
    notice = read(NOTICE)
    for split, v in notice["saved"].items():
        check(v == groups[split]["S"][0], split + " E3 baseline")
        add("saved accepts", v, NOTICE, "saved." + split, "E3 " + split)
    add("lost", len(notice["lost"]), NOTICE, "length(lost)", "E3")
    for k in ("S", "candidate"):
        add(
            k + " accepts",
            sum(c[k]["status"] == "ACCEPT" for c in notice["cases"]),
            NOTICE,
            f"cases[*].{k}.status=ACCEPT",
            "E3",
        )
        add(
            k + " reviews",
            sum(c[k]["status"] == "REVIEW" for c in notice["cases"]),
            NOTICE,
            f"cases[*].{k}.status=REVIEW",
            "E3",
        )
    for i, c in enumerate(notice["cases"]):
        add("frozen value", c["S"]["value"], NOTICE, f"cases[{i}].S.value", "E3")
    faults = read(FAULT)
    for name, data in faults.items():
        for status, v in data["S"].items():
            add(name + " " + status, v, FAULT, name + ".S." + status, "faults", "software-test")
    for names, status in [
        (["digit_flip", "neighbour_column", "neighbour_row", "wrong_unit_or_period"], "REVIEW"),
        (["drop_col_patram"], "ACCEPT"),
    ]:
        num = sum(faults[k]["S"][status] for k in names)
        den = sum(sum(faults[k]["S"].values()) for k in names)
        add(
            status,
            f"{num}/{den}",
            FAULT,
            "+".join(names) + ".S." + status + "/all",
            "faults",
            "software-test",
        )
    trace = rows(TRACE)
    for family in ("clipped_column", "small_print"):
        subset = [r for r in trace if r["family"] == "holdout-" + family and r["variant"] == "hard"]
        check(all(r["status"] == "REVIEW" for r in subset if r["arm"] == "S"), family)
        add(
            family + " held",
            sum(r["arm"] == "S" for r in subset),
            TRACE,
            f"holdout-{family}/hard/S/REVIEW",
            "phase4",
            "synthetic",
        )
    pilot = "release/replay/pilot/blind-replay-input.json"
    hero = next(x for x in read(pilot) if x["page"]["page_id"] == HERO)
    add(
        "hero",
        hero["reads"]["B1"]["primary"],
        pilot,
        HERO + ".reads.B1.primary",
        "pilot",
        "development",
    )
    for key in ("eval-1-1-clean", "eval-3-1-hard", "eval-7-1-hard"):
        row = next(r for r in trace if r["id"] == key and r["arm"] == "B1")
        add("B1 value", row["value"], TRACE, key + "/B1/value", "phase4", "synthetic")
    benchmark = POST + "fintabnetqa/README.md"
    value = re.search(
        r"omitted the dollar sign from ([\d,]+)", Path(benchmark).read_text(encoding="utf8")
    )[1]
    add("currency omission", value, benchmark, "DGX_2012_page_117.pdf1355_2", "FinTabNetQA")
    add("expected currency", "$" + value, benchmark, "DGX_2012_page_117.pdf1355_2", "FinTabNetQA")
    collected = subprocess.check_output(
        [sys.executable, "-B", "-m", "pytest", "--collect-only", "-q"], text=True
    )
    count = re.search(r"(\d+) tests collected", collected)[1]
    check(count + " tests" in Path("README.md").read_text(encoding="utf8"), "pytest count")
    add(
        "tests collected",
        count,
        "pyproject.toml",
        "pytest --collect-only -q / testpaths",
        "suite",
        "software-test",
    )
    sprint_claims(add)
    return claims


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write", action="store_true", help="Refresh after reviewing source evidence"
    )
    args = parser.parse_args()
    claims = ledger()
    expected = generate()
    for path, data in expected.items():
        target = Path("site") / path
        check(target.is_file() and target.read_bytes() == data, str(target))
    for folder in ("data", "pages", "py"):
        for p in (Path("site") / folder).rglob("*"):
            if p.is_file():
                check(p.relative_to("site").as_posix() in expected, "unexpected " + str(p))
    # Pin reviewed numeric prose too, including version numbers, caveats and rounded figures.
    for name in [
        "README.md",
        "REPORT.md",
        "scripts/demo.html",
        "site/app.js",
        "site/index.html",
        *sorted(p.as_posix() for p in Path("site/data").glob("*")),
    ]:
        body = Path(name).read_text(encoding="utf8")
        plain = re.sub(r"[\W_]+", " ", body.lower())
        for phrase in BANNED:
            check(phrase.lower().replace("-", " ") not in plain, name + " forbidden wording")
        if not name.endswith(".json"):
            lines = "\n".join(s.strip() for s in body.splitlines() if re.search(r"\d", s))
            claims.append(
                [
                    "numeric text SHA256",
                    digest(lines.encode()),
                    name,
                    "ordered lines containing digits",
                    "publication",
                    "software-test",
                ]
            )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["claim", "value", "file", "row", "dataset", "label"])
    writer.writerows(claims)
    if args.write:
        LEDGER.parent.mkdir(exist_ok=True)
        LEDGER.write_bytes(buf.getvalue().encode())
    check(
        LEDGER.read_bytes() == buf.getvalue().encode(),
        "claim ledger or published numeric text drift",
    )
    print(
        f"PASS: {len(claims)} ledger rows, README.md, REPORT.md, site/data, frozen demo assets and wording."
    )


if __name__ == "__main__":
    main()
