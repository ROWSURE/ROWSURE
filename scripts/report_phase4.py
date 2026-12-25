"""Produce shareable tables from the locked synthetic evaluation."""
import csv
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import hypergeom, binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT)]
from evaluate import _eval_row  # noqa: E402
from rowsure.arms import ARMS  # noqa: E402
from rowsure.contracts import Decision, Gold, Request  # noqa: E402
from rowsure.fault_inject import run_fault_suite  # noqa: E402
from rowsure.metrics import family_stats, metrics  # noqa: E402
from rowsure.runner import digest, encode  # noqa: E402

source = ROOT / 'private/phase4-linux'
out = ROOT / 'release/phase4'


def load(path):
    return json.loads(path.read_bytes())


def write_csv(name, records):
    with (out / name).open('w', newline='', encoding='utf8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


def enrichment(baseline, shipped):
    """Exact upper tail for blocked errors, conditioned on each family's margins."""
    distribution = np.array([1.0])
    observed = 0
    for family in sorted({r['family_id'] for r in baseline}):
        pairs = [(b, s) for b, s in zip(baseline, shipped) if b['family_id'] == family]
        errors = sum(b['wrong'] for b, _ in pairs)
        held = sum(s['status'] != 'ACCEPT' for _, s in pairs)
        observed += sum(b['wrong'] and s['status'] != 'ACCEPT' for b, s in pairs)
        pmf = hypergeom.pmf(np.arange(errors + 1), len(pairs), errors, held)
        distribution = np.convolve(distribution, pmf)
    return float(distribution[observed:].sum())


def plot(totals):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.4))
    for ax, accuracy in zip(axes, (True, False)):
        groups = {}
        for row in totals:
            if accuracy:
                if not row['accepted']:
                    continue
                xy = 100 * row['review'], 100 * row['accepted_accuracy']
            else:
                xy = 100 * row['silent_errors'], 100 * row['correct_yield']
            groups.setdefault(xy, []).append(row['arm'])
        for (x, y), arms in groups.items():
            color = '#00785a' if 'S' in arms else '#274879'
            ax.scatter(x, y, color=color, s=75, zorder=3)
            offset = (8, -13 if 'B0' in arms else 6)
            ax.annotate(' / '.join(arms), (x, y), xytext=offset, textcoords='offset points',
                        color=color, weight='bold')
        ax.set_xlabel('Sent to review (%)' if accuracy else 'Wrong accepts per 100')
        ax.set_ylabel('Accepted accuracy (%)' if accuracy else 'Correct accepts per 100')
        ax.set_xlim((5, 24) if accuracy else (-0.4, 5.4))
        ax.set_ylim((93, 101) if accuracy else (-5, 95))
        ax.grid(alpha=.2)
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle('RowSure   /   120 synthetic requests under sealed scoring', fontsize=16)
    fig.text(.07, .07, 'U, I, F and G accepted nothing, so their accepted accuracy is undefined.')
    fig.text(.07, .025, 'All five baseline errors involve readable amounts on pages labelled unanswerable.')
    fig.tight_layout(rect=(0, .12, 1, .98), w_pad=3)
    fig.savefig(out / 'comparison.png', dpi=170)
    plt.close(fig)


def main():
    out.mkdir(exist_ok=True, parents=True)
    lock = load(source / 'lock.json')
    if digest((source / 'decisions.json').read_bytes()) != lock['decisions_sha256']:
        raise ValueError('Decision lock mismatch')
    items = load(source / 'blind-replay-input.json')
    decisions = load(source / 'decisions.json')
    indexed = {(d['request_id'], d['arm']): Decision.model_validate(d) for d in decisions}
    if len(indexed) != len(decisions) or len(indexed) != len(items) * len(ARMS):
        raise ValueError('Decision inventory mismatch')
    rows = {a: [] for a in ARMS}
    inventory = []
    traces = []
    for item in items:
        q = Request.model_validate(item['request'])
        g = Gold.model_validate(item['gold'])
        w = item['witness']
        uid = q.request_id
        variant = uid.rsplit('-', 1)[1]
        # Generator defines the long near-row layout with five plans, others with three.
        expected = 5 if g.family_id.endswith('near_rows') else 3
        names = {f'Plan {letter}' for letter in 'ABCDE'[:expected]}
        tables = [t for t in w['tables'] if t['title_text'] == q.table_title]
        cells = [c for c in w['cells'] if len(tables) == 1 and c['table_id'] == tables[0]['table_id']]
        seen = {c['col'] for c in cells if c['col']}
        inventory.append(dict(id=uid, expected=expected, exact=seen == names,
                              missed=len(names - seen), extra=len(seen - names),
                              complete=item['complete'], ocr=w['status']))
        for arm in ARMS:
            d = indexed[uid, arm]
            r = _eval_row(d, g, q, item['complete'])
            rows[arm].append(dict(r, variant=variant))
            traces.append(dict(id=uid, arm=arm, variant=variant, family=g.family_id,
                               status=d.status, reason=d.reasons[0], value=d.value,
                               correct=r['correct'], wrong=r['wrong'], source_ok=r['source_ok'],
                               sources=' '.join(d.sources)))
    write_csv('inventory.csv', inventory)
    write_csv('traces.csv', traces)
    totals, slices = [], []
    for arm, records in rows.items():
        m = metrics(records)
        interval = binomtest(m['accepted'], m['n']).proportion_ci()
        totals.append(dict(arm=arm, **m, coverage_low=interval.low, coverage_high=interval.high))
        for family in sorted({r['family_id'] for r in records}):
            for variant in ('clean', 'hard', 'harmless'):
                subset = [r for r in records if r['variant'] == variant and r['family_id'] == family]
                slices.append(dict(arm=arm, family=family, variant=variant, **metrics(subset)))
    write_csv('metrics.csv', totals)
    write_csv('stress.csv', slices)
    plot(totals)
    timing = np.array([r['elapsed_seconds'] for r in load(source / 'reads.json')])
    summary = dict(lock=lock, join=load(source / 'join.json'),
                   b1_vs_s=family_stats(rows['B1'], rows['S']),
                   f_vs_s=family_stats(rows['S'], rows['F']),
                   enrichment_p=enrichment(rows['B1'], rows['S']),
                   ocr=Counter(r['ocr'] for r in inventory),
                   exact_headers=sum(r['exact'] for r in inventory),
                   missed_headers=sum(r['missed'] for r in inventory),
                   wrong_on_incomplete=sum(r['status'] == 'ACCEPT' and not r['complete'] for r in rows['S']),
                   seconds=float(timing.sum()), seconds_p50=float(np.median(timing)),
                   seconds_p95=float(np.percentile(timing, 95)))
    (out / 'statistics.json').write_bytes(encode(summary))
    (out / 'injected-faults.json').write_bytes(encode(run_fault_suite(40)))
    for r, shipped in zip(rows['B1'], rows['S']):
        if r['wrong'] or (r['correct'] and not shipped['correct']):
            name = r['id'] + '.png'
            shutil.copyfile(ROOT / 'private/phase4-synthetic/pages' / name, out / name)
    print(summary)


if __name__ == '__main__':
    main()
