"""Post-freeze diagnostics on saved records and fictional local OCR cases."""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from evaluate import _judge  # noqa: E402
from post_freeze.notice_check import notice_check  # noqa: E402
from rowsure.adapters import amount  # noqa: E402
from rowsure.arms import run  # noqa: E402
from rowsure.contracts import Gold, Page, Request, Witness  # noqa: E402
from rowsure.fault_inject import make_clean_case  # noqa: E402
from rowsure.locate import RealWitness  # noqa: E402
from rowsure.runner import digest  # noqa: E402

OUT = ROOT / "release/post_freeze"
SIGNALS = OUT / "trust_signals"
NOTICE = OUT / "notice_check"
POLICY = yaml.safe_load((ROOT / 'configs/policy.yaml').read_bytes())


def save(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode())


def fixture(name, heading, caption, requested):
    path = NOTICE / (name + '.png')
    image = Image.new('RGB', (960, 540), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('arial.ttf', 27)
    draw.text((55, 32), heading, font=font, fill='black')
    draw.text((55, 86), 'BTech    INR per semester', font=font, fill='black')
    draw.text((55, 154), caption, font=font, fill='black')
    xs = [55, 445, 675, 905]
    for x in xs:
        draw.line((x, 210, x, 450), fill='black', width=3)
    for y in range(210, 451, 80):
        draw.line((55, y, 905, y), fill='black', width=3)
    rows = [('Fee description', 'Plan A', 'Plan B'), ('Tuition Fee', '12,000', '17,000'),
            ('Hostel Fee', '14,500', '19,500')]
    for i, row in enumerate(rows):
        for x, value in zip(xs, row):
            draw.text((x + 16, 232 + i * 80), value, fill='black', font=font)
    image.save(path)
    q, page, reader, *_ = make_clean_case(0)
    sha = digest(path.read_bytes())
    q = q.model_copy(update=dict(page_hash=sha, request_id=name, page_id=name, table_title=requested))
    page = page.model_copy(update=dict(page_hash=sha, page_id=name, source_sha256=sha,
                                       image_path=str(path), width=image.width, height=image.height))
    reader = reader.model_copy(update=dict(page_hash=sha, request_id=name, title=caption))
    w = RealWitness(tessdata=ROOT / 'private/tessdata').extract(page)
    if w.status != 'read':
        raise ValueError(w.fault)
    s = run(q, page, {'B1': reader}, w, 'S', POLICY)
    return dict(request=requested, caption=caption, image_hash=sha, reader='injected', ocr=w.engine,
                S=s.model_dump(), candidate=notice_check(s, q, w).model_dump())


def minimum(read, value):
    text = read['raw_text'] or ''
    start = text.rfind(value)
    if start < 0:
        return None
    return min((t['probability'] for t in read['token_scores'] or []
                if t['char_start'] is not None and t['char_end'] is not None
                and t['char_start'] < start + len(value) and t['char_end'] > start), default=None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('development', type=Path)
    args = parser.parse_args()
    data = args.development.read_bytes()
    if digest(data) != json.loads((ROOT / 'freeze.json').read_bytes())['manifests']['e1_items']:
        raise ValueError('Development hash mismatch')
    SIGNALS.mkdir(exist_ok=True)
    NOTICE.mkdir(exist_ok=True)
    cases = json.loads(data) + json.loads((ROOT / 'release/replay/phase4/blind-replay-input.json').read_bytes())
    counts = defaultdict(lambda: defaultdict(Counter))
    errors, lost = [], []
    costs = Counter()
    saved = Counter()
    timing = defaultdict(list)
    for item in cases:
        q = Request(**item['request'])
        page = Page(**item['page'])
        w = Witness(**item['witness'])
        gold = Gold(**item['gold'])
        split = {'pilot-v1': 'pilot', 'calibration-v1': 'calibration'}.get(q.run_id, 'phase4')
        ds = {arm: run(q, page, item['reads'], w, arm, POLICY) for arm in ('B0', 'B1', 'O', 'S')}
        if ds['S'].status == 'ACCEPT':
            saved[split] += 1
            if notice_check(ds['S'], q, w).status != 'ACCEPT':
                lost.append(q.request_id)
        values = {a: amount(q.adapter, d.value) for a, d in ds.items()}
        agree = values['B0'] is not None and values['B0'] == values['B1']
        counts[split]['ask_twice'][('right' if _judge(ds['B0'], gold, q)[0] else 'wrong')
                                   if agree else 'review'] += 1
        for arm, d in ds.items():
            right = _judge(d, gold, q)[0]
            outcome = ('right' if right else 'wrong') if d.status == 'ACCEPT' else d.status.lower()
            counts[split][arm][outcome] += 1
            if arm not in ('B0', 'B1'):
                continue
            if split == 'phase4':
                timing[arm].append(item['reads'][arm]['elapsed_seconds'])
                continue
            if d.status != 'ACCEPT':
                continue
            prob = minimum(item['reads'][arm], d.value)
            signals = dict(native_abstain=item['reads'][arm]['status'] == 'absent',
                           prompt_disagreement=all(values[a] is not None for a in ('B0','B1')) and not agree,
                           no_prompt_agreement=not agree, low_token=prob is not None and prob < .9,
                           missing_probability=prob is None,
                           ocr_disagreement=values['O'] is not None and values['O'] != values[arm],
                           ocr_no_confirmation=values['O'] != values[arm],
                           rowsure_hold=ds['S'].status != 'ACCEPT')
            if right:
                costs.update(signals)
            else:
                errors.append(dict(split=split, id=q.request_id, arm=arm, min_probability=prob,
                                   s_status=ds['S'].status, s_reason=ds['S'].reasons[0], **signals))
    with (SIGNALS / 'errors.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=errors[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(errors)
    times = {a:dict(mean=np.mean(v), median=np.median(v), p95=np.percentile(v, 95)) for a,v in timing.items()}
    save(SIGNALS / 'summary.json', dict(counts=counts, correct_withheld=costs, seconds=times))
    print(counts, costs, times, saved, lost)
    tests = [fixture('caption', 'Fictional college', 'Boys hostel fees', 'Girls hostel fees'),
             fixture('year', 'Fictional college 2025-26', 'Hostel fees', 'Hostel fees 2026-27')]
    save(NOTICE / 'results.json', dict(saved=saved, lost=lost, cases=tests))
    print([(t['S']['reasons'], t['candidate']['reasons']) for t in tests])


if __name__ == '__main__':
    main()
