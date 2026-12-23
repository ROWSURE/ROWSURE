"""Seeded fictional development pages. Semantic changes precede HTML rendering."""
import argparse
import hashlib
import json
import random
from pathlib import Path

from jinja2 import Environment, select_autoescape
from playwright.sync_api import sync_playwright

TEMPLATE = '''<!doctype html><html lang="en"><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:36px;color:#222;background:#fff;font-family:Arial,sans-serif;
font-size:{{ font }}px}h1{font: bold {{ font+8 }}px Georgia,serif;text-align:center;margin:10px 0}
h2{font-size:{{ font+2 }}px;margin-top:30px}table{border-collapse:collapse;width:100%;table-layout:fixed}
td,th{border:1px solid #444;padding:10px 4px;overflow-wrap:anywhere;text-align:center}
th{background:#f1f1ed}th:first-child,td:first-child{width:22%;text-align:left}
.note{font-size:{{ font-2 }}px;margin-top:24px}</style>
<h1>FICTIONAL {{ institution }} COLLEGE</h1><p>UG Hostel fees · 2026–27 · INR per semester</p>
{% for table in tables %}<h2>{{ table.title }}</h2><table>
{% if table.merged %}<tr><th rowspan="2">Fee description</th><th colspan="{{ table.columns|length }}">Amount (INR)</th></tr>
<tr>{% for col in table.columns %}<th>{{ col }}</th>{% endfor %}</tr>
{% else %}<tr><th>Fee description</th>{% for col in table.columns %}<th>{{ col }}</th>{% endfor %}</tr>{% endif %}
{% for row in table.rows %}<tr><td>{{ row.label }}</td>{% for val in row['values'] %}<td>{{ val or '' }}</td>{% endfor %}</tr>{% endfor %}
</table>{% endfor %}<p class="note">Fictional training fixture. Figures are printed amounts only.</p></html>'''


def make_record(family, index, seed):
    rng=random.Random(seed+100*family+index)
    columns = ['Category A','Category B'] if family!=1 else [f'Group {n+1}' for n in range([6,8,10,12,13,14][index])]
    if family==3:
        columns=['Rent','Deposit','Services','Total']
    target='Seat rent' if family!=3 else 'Hostel charges'
    rows=[]
    for label in ['Seat rental',target,'Mess advance','Maintenance','Total']:
        values=[f'{rng.randrange(1000,90000):,}' for _ in columns]
        rows.append({'label':label,'values':values})
    if family==1:
        rows[2]['values'][3]=None
    if index==4:
        rows[1]['values']=[rows[1]['values'][0] for _ in columns]
    table={'title':'Table B — UG fees','columns':columns,'merged':family in (0,1), 'rows':rows}
    tables=[table]
    if family==2:
        other={'title':'Table A — PG fees','columns':columns,'merged':False,
               'rows':[{'label':r['label'],'values':[f'{rng.randrange(1000,90000):,}' for _ in columns]}
                       for r in rows]}
        tables.insert(0,other)
    return {'institution':f'Example {family+1}-{index+1}', 'font':15 if index<3 else 22,
            'tables':tables,'row':target,'column':columns[-1], 'table_title':table['title'],
            'hard':index<3, 'family_id':f'dev-{family+1}', 'target_table':len(tables)-1}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--seed',type=int,default=7301)
    p.add_argument('--output',type=Path,default=Path('private/pilot'))
    p.add_argument('--browser-channel',default='msedge')
    args=p.parse_args()
    output=args.output
    for folder in ('pages','html','records','gold'):
        (output/folder).mkdir(parents=True,exist_ok=True)
    template=Environment(autoescape=select_autoescape(default=True)).from_string(TEMPLATE)
    manifest=[]
    keys=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel=args.browser_channel,headless=True)
        tab=browser.new_page(viewport={'width':1400,'height':1550},device_scale_factor=1)
        for family in range(4):
            for index in range(6):
                parent=make_record(family,index,args.seed)
                sibling=json.loads(json.dumps(parent))
                relation=('same','changes','unsafe')[index%3]
                row=sibling['tables'][sibling['target_table']]['rows'][1]
                if relation=='same':
                    sibling['tables'][sibling['target_table']]['rows'][0]['values'][0]='99,001'
                elif relation=='changes':
                    row['values'][-1]='97,321'
                else:
                    row['label']='Seat rental fee' if parent['row']=='Seat rent' else 'Other charges'
                    row['values'][-1]=None
                parent_id=hashlib.sha256(f'{args.seed}/{family}/{index}'.encode()).hexdigest()[:16]
                for kind, record in [('parent',parent),('sibling',sibling)]:
                    opaque=hashlib.sha256(f'{parent_id}/{kind}'.encode()).hexdigest()[:20]
                    html=template.render(**record)
                    (output/'html'/f'{opaque}.html').write_text(html,encoding='utf-8')
                    (output/'records'/f'{opaque}.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
                    tab.set_content(html)
                    path=output/'pages'/f'{opaque}.png'
                    tab.screenshot(path=str(path),full_page=True,animations='disabled')
                    manifest.append(dict(id=opaque,page_hash=hashlib.sha256(path.read_bytes()).hexdigest(),
                                         family_id=record['family_id'],parent_id=parent_id,kind=kind,
                                         relation=relation,hard=record['hard'],row=record['row'],
                                         column=record['column'],table_title=record['table_title']))
                    unsafe=kind=='sibling' and relation=='unsafe'
                    value=None if unsafe else record['tables'][record['target_table']]['rows'][1]['values'][-1]
                    keys.append({'id':opaque,'value':value,'answerable':not unsafe,
                                 'truth_source':'generator_plus_key','requires_independent_visible_review':True})
        browser.close()
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (output/'gold/key.json').write_text(json.dumps(keys,indent=2),encoding='utf-8')
    print(f'{len(manifest)} images, {sum(m["hard"] for m in manifest)} hard-design images, 24 pairs')


if __name__=='__main__':
    main()
