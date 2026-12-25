"""Create a private Linux comparison notebook from the exact local synthetic crops."""
import ast
import base64
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def extract_node(path, name):
    source=path.read_text(encoding='utf-8')
    parsed=ast.parse(source)
    node=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name==name)
    return ast.get_source_segment(source,node)


def main():
    local=ROOT/'private/phase1/ocr_comparison'
    rows=json.loads((local/'items.json').read_text(encoding='utf-8'))
    fields={'raw','kind','lang','blur','file','sha256'}
    rows=[{k:v for k,v in row.items() if k in fields} for row in rows]
    inputs={r['file']:base64.b64encode((local/'samples'/r['file']).read_bytes()).decode() for r in rows}
    install='''import sys, subprocess
subprocess.check_call([sys.executable,'-m','pip','install','rapidocr==3.10.1','onnxruntime==1.32.0','tesserocr==2.13.0'])
'''
    prepare='''import hashlib, base64, json, sys, unicodedata
from pathlib import Path
from functools import lru_cache
from PIL import Image
from urllib.request import urlretrieve
out=Path('/kaggle/working/ocr-comparison')
out.mkdir(parents=True,exist_ok=True)
samples=Path('/kaggle/temp/rowsure-ocr-crops'); samples.mkdir(parents=True,exist_ok=True)
tessdata=Path('/kaggle/temp/rowsure-tessdata'); tessdata.mkdir(parents=True,exist_ok=True)
expected={'eng':'8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba','hin':'bd2e65a2184af08a167b0be2439e91fa5edbc4394399ca2f692b843ae26e78d6'}
for lang, digest in expected.items():
    target=tessdata/f'{lang}.traineddata'
    urlretrieve(f'https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/{lang}.traineddata',target)
    assert hashlib.sha256(target.read_bytes()).hexdigest()==digest
'''
    prep_data=f'records={rows!r}\nencoded={inputs!r}\n'+'''for row in records:
    data=base64.b64decode(encoded[row['file']])
    assert hashlib.sha256(data).hexdigest()==row['sha256']
    (samples/row['file']).write_bytes(data)
del encoded
'''
    engine='@lru_cache(maxsize=2)\n'+extract_node(ROOT/'src/rowsure/witness.py','_engine')
    grammar=(ROOT/'src/rowsure/amounts.py').read_text(encoding='utf-8')
    compare=extract_node(ROOT/'scripts/ocr_comparison.py','normalize')+'\n'+extract_node(
        ROOT/'scripts/ocr_comparison.py','compare_samples')
    cells=[{'cell_type':'code','execution_count':None,'metadata':{},'outputs':[],
            'source':source.splitlines(keepends=True)} for source in (
                install,prepare,prep_data,grammar+'\n'+engine+'\n'+compare,
                'compare_samples(samples, records, out, tessdata)\n')]
    nb={'cells':cells,'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'}},
        'nbformat':4,'nbformat_minor':4}
    directory=ROOT/'private/kaggle-ocr-linux'
    directory.mkdir(exist_ok=True)
    (directory/'ocr-linux.ipynb').write_text(json.dumps(nb,ensure_ascii=False),encoding='utf-8')
    metadata={'id':os.environ['KAGGLE_USERNAME'] + '/rowsure-phase1-ocr-linux','title':'RowSure Phase1 OCR Linux',
              'code_file':'ocr-linux.ipynb','language':'python','kernel_type':'notebook',
              'is_private':True,'enable_gpu':False,'enable_tpu':False,'enable_internet':True,
              'dataset_sources':[],'kernel_sources':[],'competition_sources':[],'model_sources':[]}
    (directory/'kernel-metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
