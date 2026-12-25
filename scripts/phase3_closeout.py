"""Recover private Phase 3 inputs and replay the disclosed single-researcher calibration."""
import argparse
from collections import Counter
import csv
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
from zipfile import ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
from rowsure.contracts import Gold, Page, Read, Request  # noqa: E402
from rowsure.locate import RealWitness  # noqa: E402
from rowsure.runner import atomic, digest, encode  # noqa: E402
from evaluate import run_evaluation  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def source_index(cell, req, offset=0):
    match = re.fullmatch(re.escape(req.request_id) + r'/t([1-9]\d*)/r([1-9]\d*)/c([1-9]\d*)', cell)
    if not match:
        raise ValueError(f'Invalid source address for {req.request_id}')
    table, row, col = map(int, match.groups())
    return f'{req.page_id}/t{table}/r{row+offset}/c{col}'


def validate_reads(rows, tasks):
    expected = Counter((t['request']['request_id'], t['request']['run_id'], t['page']['page_hash'], a, p)
                       for t in tasks for a,p in [('B0','direct'), ('B1','block_json')])
    parsed = [Read.model_validate(row) for row in rows]
    actual = Counter((r.request_id, r.run_id, r.page_hash, r.arm, r.prompt_id) for r in parsed)
    if expected != actual or any(r.origin != 'model' for r in parsed):
        raise ValueError('Incomplete or mismatched model reads')
    return {(r.request_id,r.arm): r.model_dump() for r in parsed}


def recover_pilot(ws, out):
    pilot = ws / 'private/pilot'
    spec = importlib.util.spec_from_file_location('pilot_generator', ROOT / 'generator/pilot.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    manifest = read(pilot / 'manifest.json')
    keys = {k['id']:k for k in read(pilot / 'gold/key.json')}
    tasks = read(ws / 'private/phase3-handoff/pilot-e1/tasks.json')
    indexed = {t['request']['request_id']:t for t in tasks}
    families = {row['id']:row for row in manifest}
    labels = {}
    for family in range(4):
        for index in range(6):
            parent = module.make_record(family,index,7301)
            sibling = json.loads(json.dumps(parent))
            relation = ('same','changes','unsafe')[index%3]
            row = sibling['tables'][sibling['target_table']]['rows'][1]
            if relation == 'same':
                sibling['tables'][sibling['target_table']]['rows'][0]['values'][0] = '99,001'
            elif relation == 'changes':
                row['values'][-1] = '97,321'
            else:
                row['label'] = 'Seat rental fee' if parent['row']=='Seat rent' else 'Other charges'
                row['values'][-1] = None
            parent_id = digest(f'7301/{family}/{index}'.encode())[:16]
            for kind, record in [('parent',parent),('sibling',sibling)]:
                uid = digest(f'{parent_id}/{kind}'.encode())[:20]
                if read(pilot / f'records/{uid}.json') != record:
                    raise ValueError('Pilot semantic record differs from the seeded generator')
                task = indexed[uid]
                page = Page.model_validate(task['page'])
                image = ws / 'private/phase3-handoff/pilot-e1' / page.image_path
                if digest(image.read_bytes()) != page.page_hash:
                    raise ValueError('Original pilot pixels differ from existing inference')
                value = None if kind=='sibling' and relation=='unsafe' else record['tables'][record['target_table']]['rows'][1]['values'][-1]
                if keys[uid]['value'] != value or keys[uid]['answerable'] != (value is not None):
                    raise ValueError('Pilot generator key mismatch')
                gold = Gold(run_id=page.run_id, page_hash=page.page_hash, arm='F', request_id=uid,
                            truth_source='generator_plus_key', readable=True, family_id=record['family_id'],
                            parent_id=parent_id, value=value, answerable=value is not None,
                            source_cell=[] if value is None else [f'{page.page_id}/t{record["target_table"]+1}/r2/c{len(record["tables"][-1]["columns"])}'])
                labels[uid] = gold.model_dump()
    if len(labels) != 48:
        raise ValueError('Pilot recovery requires 48 records')
    with ZipFile(ws/'private/phase2-handoff/results/RowSure-Results.zip') as archive:
        raw = archive.read('reads.json')
        run = json.loads(archive.read('run.json'))
    if digest(raw) != run['reads']:
        raise ValueError('Phase 2 read checksum mismatch')
    reads = validate_reads(json.loads(raw),tasks)
    atomic(out/'pilot-gold.json',encode(list(labels.values())))
    atomic(out/'pilot-recovered-lock.json',encode(dict(labels=list(labels.values()),seed=7301,
        provenance='deterministic generator key recovery under single-researcher workflow',
        original_inference_label_seal=run['settings']['seal'],
        original_label_lock_recovered=False, semantic_records_verified=48,
        pixel_source='Original worker ZIP paired to saved reads; local alternate render hashes differ',
        alternate_render_hash_differences=sum(indexed[k]['page']['page_hash']!=families[k]['page_hash'] for k in indexed))))
    return tasks, labels, reads


def prepare_calibration(ws, downloads, out):
    prep=ws/'private/phase3-handoff/calibration-prep'
    tasks=read(prep/'final-batch/tasks.json')
    meta=read(downloads/'run-Cal.json')
    raw=(downloads/'reads-Cal.json').read_bytes()
    if digest(raw)!=meta['reads_sha256'] or digest(encode(tasks))!=meta['settings']['tasks_sha256']:
        raise ValueError('Calibration reads or request manifest checksum mismatch')
    if meta['settings']['precision']!='fp16' or meta['count']!=180:
        raise ValueError('Unexpected calibration runtime')
    for name in ('reads-Cal.json','run-Cal.json','calibration_adjudicated_labels.json','calibration_verified_labels.csv'):
        atomic(out/'originals'/name,(downloads/name).read_bytes())
    reads=validate_reads(json.loads(raw),tasks)
    supplied={g['request_id']:g for g in read(downloads/'calibration_adjudicated_labels.json')}
    retained=[t for t in tasks if t['page']['page_id']!='cal-24']
    if len(retained)!=87:
        raise ValueError('Expected 87 retained calibration requests')
    gold={}
    audit=[]
    for task in retained:
        req=Request.model_validate(task['request'])
        page=Page.model_validate(task['page'])
        row=supplied[req.request_id]
        if row['page_hash']!=page.page_hash:
            raise ValueError('Calibration gold image mismatch')
        # Row numbers start after the final column header. Section separator rows
        # below that header count as physical body rows. The IIT Bombay forms
        # omitted one such separator in their logical line numbering.
        offset=1 if req.page_id in ('cal-05','cal-06') else 0
        cells=[source_index(c,req,offset) for c in row['sources']]
        if offset:
            audit.append(dict(request_id=req.request_id,old=row['sources'],new=cells,
                              reason='Count the body section separator after the column headings'))
        g=Gold(run_id=req.run_id,arm='F',page_hash=req.page_hash,request_id=req.request_id,
               truth_source='single_verified',readable=row['readable'],family_id=row['family_id'],
               parent_id=row['parent_id'],source_cell=cells,value=row['value'],answerable=row['answerable'])
        gold[req.request_id]=g.model_dump()
    atomic(out/'calibration-gold.json',encode(list(gold.values())))
    atomic(out/'row-address-audit.json',encode(audit))
    atomic(out/'calibration-tasks.json',encode(retained))
    return retained,gold,reads


def assemble(tasks, gold, reads, image_root, ocr, dest):
    witnesses={}
    items=[]
    for task in tasks:
        req=Request.model_validate(task['request'])
        p=Page.model_validate(task['page'])
        path=(image_root/p.image_path).resolve()
        if digest(path.read_bytes())!=p.page_hash:
            raise ValueError('Image mismatch before local OCR')
        page=p.model_copy(update={'image_path':str(path)})
        if p.page_id not in witnesses:
            witnesses[p.page_id]=ocr.extract(page).model_dump()
            print(f'{dest.name}: OCR {len(witnesses)} pages',flush=True)
        items.append(dict(request=req.model_dump(),page=page.model_dump(),gold=gold[req.request_id],
            reads={a:reads[(req.request_id,a)] for a in ('B0','B1')},witness=witnesses[p.page_id],complete=True))
    atomic(dest/'witnesses.json',encode(witnesses))
    return items


def licences(out):
    path=ROOT/'configs/licences.csv'
    with path.open(encoding='utf-8-sig',newline='') as source:
        reader=csv.DictReader(source)
        fields,rows=reader.fieldnames,list(reader)
    kept=[]
    for row in rows:
        if row['institution']=='NIT Durgapur' and row['split']=='calibration':
            row=dict(row,split='excluded',may_use_on_cloud='no',notes='Excluded institution; cal-24 omitted from E1 and all Phase 4 inputs.')
        elif row['split']=='calibration':
            row=dict(row,may_process='yes',may_use_on_cloud='yes',may_redistribute='no')
            row['notes']='Publicly published institutional fee notices; no personal subject records in retained pages; owner-approved private cloud processing for non-commercial hackathon evaluation. Reserve source institution and template family for calibration.'
        kept.append(row)
    import io
    text=io.StringIO(newline='')
    writer=csv.DictWriter(text,fieldnames=fields)
    writer.writeheader()
    writer.writerows(kept)
    atomic(path,text.getvalue().encode())
    atomic(out/'licence-ledger.json',encode(kept))


def replay(items,out):
    configs=out/'configs'
    summaries={}
    choices=[]
    for allowed in (False,True):
        directory=configs/('common-on' if allowed else 'common-off')
        directory.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'configs/experiments.yaml',directory/'experiments.yaml')
        policy=yaml.safe_load((ROOT/'configs/policy.yaml').read_bytes())
        policy['allow_common']=allowed
        (directory/'policy.yaml').write_text(yaml.safe_dump(policy),encoding='utf8')
        summary=run_evaluation(mode='replay',config_path=directory/'experiments.yaml',split='calibration',seed=7301,
            items=items,out_dir=out/('common-on' if allowed else 'common-off'),
            calibration_scores_path=out/('scores-common-on.json' if allowed else 'scores-common-off.json'))
        scores=read(out/('scores-common-on.json' if allowed else 'scores-common-off.json'))
        summaries[str(allowed)]=dict(summary=summary,scores=scores)
        for arm,m in scores.items():
            choices.append(dict(arm=arm,allow_common=summary['common_mode']['allowed'],**m))
    best=max(c['selection_score'] for c in choices)
    eligible=[c for c in choices if best-c['selection_score']<=2+1e-9]
    winner=min(eligible,key=lambda c:(('S','U','I','F').index(c['arm']),c['allow_common']))
    atomic(out/'selection.json',encode(dict(winner=winner,comparison=summaries,
        label_method='single audited verification pass; pilot generator recovery',
        tie_rule='Simplest arm within two points per 100; common off when both settings tie')))
    policy=yaml.safe_load((ROOT/'configs/policy.yaml').read_bytes())
    policy['allow_common']=winner['allow_common']
    (ROOT/'configs/policy.yaml').write_text(yaml.safe_dump(policy,sort_keys=False),encoding='utf8')
    atomic(ROOT/'private/calibration-scores.json',encode(summaries[str(winner['allow_common'])]['scores']))
    print(json.dumps(dict(winner=winner,comparison=summaries),indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--downloads',type=Path,default=Path(r'C:\Users\Prabhav\Downloads'))
    args=parser.parse_args()
    ws=args.workspace.resolve()
    out=ROOT/'private/phase3-final'
    out.mkdir(parents=True,exist_ok=True)
    pilot,pilot_gold,pilot_reads=recover_pilot(ws,out)
    cal,cal_gold,cal_reads=prepare_calibration(ws,args.downloads,out)
    licences(out)
    ocr=RealWitness(tessdata=ws/'private/tessdata')
    pilot_items=assemble(pilot,pilot_gold,pilot_reads,ws/'private/phase3-handoff/pilot-e1',ocr,out/'pilot')
    cal_items=assemble(cal,cal_gold,cal_reads,ws/'private/phase3-handoff/calibration-prep/final-batch',ocr,out/'calibration')
    items=pilot_items+cal_items
    atomic(ROOT/'private/pilot-and-calibration.json',encode(items))
    replay(items,out)


if __name__=='__main__':
    main()
