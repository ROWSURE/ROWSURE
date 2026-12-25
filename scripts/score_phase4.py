"""Lock the synthetic Phase 4 predictions before joining the sealed gold."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT)]
from rowsure.arms import replay  # noqa: E402
from rowsure.contracts import Page, Request  # noqa: E402
from rowsure.freeze import seal_gold  # noqa: E402
from rowsure.runner import atomic, digest, encode  # noqa: E402
from rowsure.locate import RealWitness  # noqa: E402
from scripts.phase3_closeout import validate_reads  # noqa: E402
from evaluate import run_evaluation  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def lock(path, data):
    if path.exists():
        require(path.read_bytes() == data, f'Locked input differs: {path}')
    else:
        atomic(path, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('returned', type=Path)
    parser.add_argument('--out', type=Path, default=ROOT / 'private/phase4-results')
    parser.add_argument('--tessdata', type=Path, default=Path('private/tessdata'))
    args = parser.parse_args()
    source = ROOT / 'private/phase4-synthetic'
    out = args.out
    out.mkdir(exist_ok=True)
    freeze = read(ROOT / 'freeze.json')
    policy_path = ROOT / 'configs/policy.yaml'
    policy = yaml.safe_load(policy_path.read_bytes())
    require(digest(policy_path.read_bytes()) == freeze['policy_sha256'], 'Policy changed')
    run = read(args.returned / 'run.json')
    raw = (args.returned / 'reads.json').read_bytes()
    expected = dict(freeze['environment']['reported_gpu_runtime'], commit=freeze['git_commit'],
                    tasks_sha256=freeze['manifests']['synthetic_tasks'])
    require(run['settings'] == expected, 'Unexpected runtime or source')
    require(run['reads_sha256'] == digest(raw) and run['count'] == 240
            and (run['shard'], run['shards']) == (0, 1), 'Invalid shard or reads hash')
    require(digest((source / 'tasks.json').read_bytes()) == expected['tasks_sha256'], 'Tasks changed')
    tasks = read(source / 'tasks.json')
    pairs = validate_reads(json.loads(raw), tasks)
    require(len(tasks) == 120 and len(pairs) == 240, 'Incomplete read pairs')
    lock(out / 'reads.json', raw)
    lock(out / 'run.json', (args.returned / 'run.json').read_bytes())
    require(digest((args.tessdata / 'eng.traineddata').read_bytes()) ==
            freeze['ocr']['traineddata_sha256']['eng'], 'Wrong traineddata')
    ocr = RealWitness(tessdata=args.tessdata)
    items, decisions = [], []
    for index, task in enumerate(tasks, 1):
        q = Request.model_validate(task['request'])
        p = Page.model_validate(task['page'])
        image = (source / p.image_path).resolve()
        require(digest(image.read_bytes()) == p.page_hash == q.page_hash and
                q.arm == freeze['shipped_arm'] and q.page_id == p.page_id, 'Page mismatch')
        page = p.model_copy(update={'image_path': str(image)})
        w = ocr.extract(page)
        require(w.status != 'not_run', f'OCR unavailable: {w.fault}')
        reads = {a: pairs[q.request_id, a] for a in ('B0', 'B1')}
        result = replay(q, page, reads, w, policy)
        decisions.extend(d.model_dump() for d in result.values())
        items.append(dict(request=task['request'], page=task['page'], reads=reads, witness=w.model_dump()))
        if index % 20 == 0:
            print('OCR and decisions', index, flush=True)
    lock(out / 'decisions.json', encode(decisions))
    record = dict(decisions_sha256=digest(encode(decisions)), reads_sha256=digest(raw),
                  freeze_sha256=digest((ROOT / 'freeze.json').read_bytes()))
    if not (out / 'lock.json').exists():
        atomic(out / 'lock.json', encode(dict(record, locked_utc=datetime.now(timezone.utc).isoformat())))
    require(read(out / 'lock.json').items() >= record.items(), 'Prediction lock changed')
    opened = datetime.now(timezone.utc).isoformat()
    gold = read(source / 'gold.json')
    require(seal_gold(gold) == dict(count=120, sha256=freeze['gold_sha256']), 'Gold seal mismatch')
    require(digest((source / 'manifest.json').read_bytes()) == freeze['manifests']['synthetic_set'],
            'Manifest mismatch')
    truth = {g['request_id']: g for g in gold}
    manifest = {r['request_id']: r for r in read(source / 'manifest.json')}
    for item in items:
        uid = item['request']['request_id']
        require(item['page']['page_hash'] == manifest[uid]['page_hash'] == truth[uid]['page_hash'],
                'Gold provenance mismatch')
        item.update(gold=truth[uid], complete=manifest[uid]['complete'])
    if not (out / 'join.json').exists():
        atomic(out / 'join.json', encode(dict(scoring_gold_opened_utc=opened, seal=freeze['gold_sha256'])))
    lock(out / 'blind-replay-input.json', encode(items))
    print(run_evaluation(mode='replay', config_path=ROOT / 'configs/experiments.yaml', split='blind',
                         seed=freeze['seed'], items=items, out_dir=out / 'eval'))


if __name__ == '__main__':
    main()
