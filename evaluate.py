"""Phase 1 smoke replay scorer; fresh and blind evaluation arrive in later phases."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from rowsure.contracts import Decision, Gold  # noqa: E402
from rowsure.fakes import load_case, load_request_page  # noqa: E402
from rowsure.pipeline import fake_pipeline  # noqa: E402


def score(decisions: list[Decision], gold: list[Gold]):
    truth = {g.request_id: g for g in gold}
    if len(truth) != len(gold) or len({d.request_id for d in decisions}) != len(decisions):
        raise ValueError('duplicate request ID')
    if {d.request_id for d in decisions} != truth.keys():
        raise ValueError('decision and gold ID mismatch')
    counts = Counter(d.status for d in decisions)
    accepted = [d for d in decisions if d.status=='ACCEPT']
    correct = sum(truth[d.request_id].answerable and d.value == truth[d.request_id].value
                  and set(d.sources) == set(truth[d.request_id].source_cell) for d in accepted)
    return dict(N=len(decisions), A=counts['ACCEPT'], R=counts['REVIEW'], Z=counts['ABSTAIN'],
                C=correct, W=len(accepted)-correct)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--mode', choices=['replay','fresh'], required=True)
    p.add_argument('--config', type=Path, required=True)
    p.add_argument('--split', required=True)
    p.add_argument('--seed', type=int, required=True)
    args = p.parse_args()
    if args.mode != 'replay' or args.split != 'smoke':
        p.error('Phase 1 implements smoke replay only')
    config = yaml.safe_load(args.config.read_text())
    decisions, gold = [], []
    for name in config['splits']['smoke']:
        request, page = load_request_page(name)
        decisions.append(fake_pipeline(name).run(request,page,request.arm))
        gold.append(Gold.model_validate(load_case(name)['gold']))
    print(json.dumps(score(decisions,gold), sort_keys=True))


if __name__ == '__main__':
    main()
