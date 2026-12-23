"""Generate versioned integration examples and JSON schemas."""
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rowsure.contracts import RECORD_TYPES  # noqa: E402


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def main():
    fixture_dir = ROOT / 'fixtures'
    fixture_dir.mkdir(exist_ok=True)
    for name, mode, adapter, outcome in [
        ('common', 'common', 'campus_fee', 'ACCEPT'),
        ('specific', 'specific', 'campus_fee', 'ACCEPT'),
        ('row', 'row', 'generic_lookup', 'ACCEPT'),
        ('question', 'question', 'generic_lookup', 'ACCEPT'),
        ('fault', 'specific', 'campus_fee', 'REVIEW'),
        ('absent', 'specific', 'campus_fee', 'ABSTAIN'),
        ('need_column', 'specific', 'campus_fee', 'REVIEW'),
        ('nit_b5', 'specific', 'campus_fee', 'ACCEPT'),
    ]:
        nit = name == 'nit_b5'
        title = 'NIT Calicut B5 transcription fixture' if nit else 'Fictional UG hostel fee'
        row = 'Grand Total' if nit else 'Seat rent'
        headings = ['Kerala SC/ST UG students', 'Other students'] if nit else ['Plan A', 'Plan B']
        amounts = ['50,500/-', '75,500/-'] if nit else ['12,000', '12,000']
        image_path = fixture_dir / f'{name}.png'
        image = Image.new('RGB', (900, 300), 'white')
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=18)
        draw.text((20, 20), title, fill='black', font=font)
        for i, texts in enumerate([['Fee (INR)', *headings], [row, *amounts]]):
            for j, text in enumerate(texts):
                x, y = 20+j*285, 70+i*80
                draw.rectangle((x, y, x+285, y+80), outline='black', width=2)
                draw.text((x+8, y+20), text, fill='black', font=font)
        image.save(image_path)
        digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
        meta = dict(schema_version='1', run_id='fixture-'+name, page_hash=digest, arm='F')
        req_meta = dict(**meta, request_id='q-'+name)
        page = dict(**meta, page_id='p-'+name, source_sha256=digest, page_index=0,
                    image_path=f'fixtures/{name}.png', width=900, height=300, dpi=200,
                    transform=[1.,0.,0.,1.,0.,0.])
        basis = 'admission' if nit else 'semester'
        request = dict(**req_meta, page_id=page['page_id'], adapter=adapter, mode=mode,
                       programme='UG' if adapter=='campus_fee' else None,
                       row=None if mode=='question' else row,
                       column=None if mode=='common' or name=='need_column' or mode=='question' else headings[1],
                       basis=basis if adapter=='campus_fee' else None,
                       currency='INR' if adapter=='campus_fee' else None,
                       table_title=title, question='What is the Plan B seat rent?' if mode=='question' else None,
                       is_table_crop=False)
        cells, witness_cells, slots = [], [], []
        for j, (heading, amount) in enumerate(zip(headings, amounts)):
            address = f'{page["page_id"]}/t1/r1/c{j+1}'
            box = dict(x0=float(305+j*285), y0=150., x1=float(590+j*285), y1=230.)
            header_path = ['Amount (INR)', heading]
            cells.append(dict(column=heading, raw=amount, note=None, header_path=header_path))
            witness_cells.append(dict(table_id='t1', row=row, col=heading, bbox=box, raw=amount,
                                      header_path=header_path, section=title))
            slots.append(dict(address=address, bbox=box, patram=amount, witness=amount,
                              column=heading, unit='INR', period=basis, supported=True,
                              header_path=header_path, comparable_kind='category'))
        applicable = slots if mode=='common' else slots[1:]
        ids = [s['address'] for s in applicable]
        primary = applicable[0]['patram']
        read = dict(**req_meta, prompt_id='fixture', status='ok', title=title, row=row,
                    column=request['column'], basis=basis, currency='INR', cells=cells,
                    primary=primary, raw_text=json.dumps(cells), origin='injected')
        witness = dict(**meta, engine='rapidocr', engine_version='fixture', box_level='word',
                       status='read', confidence_scale='0-1', cells=witness_cells,
                       words=[dict(bbox=c['bbox'], raw_text=c['raw'], confidence=1., confidence_scale='0-1')
                              for c in witness_cells],
                       tables=[dict(table_id='t1', bbox=dict(x0=20.,y0=70.,x1=875.,y1=230.),
                                    title_text=title, rules_x=[20.,305.,590.,875.], n_cols_rules=2,
                                    n_cols_gutters=2, n_cols_amount=2, flags=[])])
        evidence = dict(**req_meta, mode=mode, adapter=adapter, slots=applicable, worlds=[ids],
                        primary=primary, primary_addresses=ids, closure='CLOSED',
                        closure_basis='LINES_AND_GAPS', n_cols_reader=2, support='SAME_VALUE',
                        clear_scope=True, hard_conflict=False, dual_absence=False)
        if name == 'fault':
            read.update(status='fault', hit_cap=True, fault={'code':'TOKEN_CAP'}, primary=None)
        if name == 'absent':
            request['row'] = 'Late fee'
            read.update(status='absent', primary=None, cells=[])
            evidence.update(dual_absence=True, primary=None, slots=[], worlds=[], primary_addresses=[])
        if name == 'need_column':
            evidence['need_column'] = True
        decision = dict(**req_meta,status=outcome, value=primary if outcome=='ACCEPT' else None,
                        sources=ids if outcome=='ACCEPT' else [], reasons=['FIXTURE_EXPECTATION'])
        gold = dict(**req_meta, truth_source='generator_plus_key', readable=True, family_id='fixture',
                    parent_id=name, source_cell=ids if name!='absent' else [],
                    value=primary if name!='absent' else None, answerable=name!='absent')
        resolution = dict(**req_meta, decision_id='d-'+name, action='manual', expected_version=0, value=primary)
        write(fixture_dir / f'{name}.json', dict(page=page, request=request, read=read, witness=witness,
              evidence=evidence, decision=decision, gold=gold, resolution=resolution))
        if name=='specific':
            write(fixture_dir / 'tesserocr_witness.json', {**witness,'engine':'tesserocr',
                  'confidence_scale':'0-100','words':[{**w,'confidence':100.,'confidence_scale':'0-100'}
                  for w in witness['words']]})
    for cls in RECORD_TYPES:
        write(ROOT / 'schemas' / f'{cls.__name__.lower()}.json', cls.model_json_schema())


if __name__ == '__main__':
    main()
