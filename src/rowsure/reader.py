"""Structured Patram record adapter for Phase 1 qualification and future inference."""
import json
from pathlib import Path

from rowsure.contracts import Fault, Read, ReadCell, TokenScore
from rowsure.patram import ask


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate key: {key}')
        result[key] = value
    return result


def parse_structured(raw):
    text = raw.strip()
    fenced = text.startswith('```') and text.endswith('```')
    if fenced:
        first, _, rest = text.partition('\n')
        if first not in ('```','```json'):
            raise ValueError('unexpected code fence')
        text=rest[:-3].strip()
    parsed=json.loads(text, object_pairs_hook=_unique_pairs)
    allowed={'status','title','row','column','basis','currency','cells','primary'}
    required=allowed-{'column'}
    if not isinstance(parsed,dict) or not required<=parsed.keys() or not parsed.keys()<=allowed:
        raise ValueError('unexpected structured fields')
    if parsed['status'] not in ('ok','absent','unclear','conflict','ambiguous'):
        raise ValueError('unknown reader status')
    parsed['cells']=[ReadCell.model_validate(c) for c in parsed['cells']]
    return parsed,fenced


class PatramReader:
    def __init__(self, processor, model, *, prompt_dir='prompts', cap=512):
        self.processor=processor
        self.model=model
        self.prompt_dir=Path(prompt_dir)
        self.cap=cap

    def read(self, page, request, arm):
        from PIL import Image
        meta=dict(run_id=request.run_id,page_hash=request.page_hash,arm=arm,
                  request_id=request.request_id,origin='model',prompt_id='direct' if arm=='B0' else 'block_json')
        task=request.model_dump(include={'mode','table_title','programme','row','column','basis','currency','question'})
        if arm=='B0':
            if request.question:
                prompt=request.question
            elif request.mode=='common':
                prompt=f'For "{request.row}", list the amount in every column, exactly as printed.'
            else:
                prompt=(self.prompt_dir/'direct.txt').read_text().format(**task)
        else:
            prompt=(self.prompt_dir/'block_json.txt').read_text().replace('{task_json}', json.dumps(task,ensure_ascii=False))
        captured={}
        try:
            with Image.open(page.image_path) as image:
                result=ask(self.processor,self.model,image,prompt,self.cap)
            captured={k:result[k] for k in ('raw_text','hit_cap','n_in_tokens','n_out_tokens','elapsed_seconds')}
            captured['token_scores']=[TokenScore.model_validate(s) for s in result['token_scores']]
            if result['fault']:
                return Read(**meta,**captured,status='fault',fault=Fault(code=result['fault']))
            if arm=='B0':
                return Read(**meta,**captured,status='ok',primary=result['raw_text'].strip())
            parsed,fenced=parse_structured(result['raw_text'])
            return Read(**meta,**captured,**parsed,fence_stripped=fenced,native_abstain=parsed['status']=='absent')
        except Exception as exc:
            return Read(**meta,**captured,status='fault',fault=Fault(code='READ_FAULT',detail=str(exc)[:300]))
