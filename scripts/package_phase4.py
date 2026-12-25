"""Package only the tasks sealed by freeze.json for private FP16 inference."""
import argparse
import ast
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('private/phase4-synthetic'))
    args=p.parse_args()
    root=args.root
    freeze=json.loads((ROOT/'freeze.json').read_bytes())
    from hashlib import sha256
    if sha256((root/'tasks.json').read_bytes()).hexdigest()!=freeze['manifests']['synthetic_tasks']:
        raise ValueError('Phase 4 tasks differ from frozen manifest')
    tasks=json.loads((root/'tasks.json').read_bytes())
    with ZipFile(root/'Phase4-Synthetic-Worker.zip') as z:
        if z.testzip() is not None or set(z.namelist())!={'tasks.json'}|{t['page']['image_path'] for t in tasks}:
            raise ValueError('Worker archive contents mismatch')
        for t in tasks:
            image=t['page']
            if sha256(z.read(image['image_path'])).hexdigest()!=image['page_hash']:
                raise ValueError('Worker image differs from frozen task')
    notebook=json.loads((ROOT/'kaggle/run_shard.ipynb').read_bytes())
    for cell in notebook['cells']:
        cell['source']=[line.replace('ROWSURE_REF = "origin/phase3"',f'ROWSURE_REF = "{freeze["git_commit"]}"')
                            .replace('WORKER_DATASET = "rowsure-phase-3-pilot"','WORKER_DATASET = "rowsure-phase-4-synthetic"')
                       for line in cell['source']]
        if cell['cell_type']=='code' and any('import torch' in line for line in cell['source']):
            cell['source'].append('\nassert sys.version.split()[0] == "3.13.16", "Use the frozen Kaggle Python runtime"\n')
            cell['source'].append('assert str(torch.__version__) == "2.11.0+cu130" and torch.version.cuda == "13.0", "Use the frozen PyTorch/CUDA runtime"\n')
        if cell['cell_type']=='code':
            ast.parse(''.join(cell['source']))
            if cell.get('outputs'):
                raise ValueError('Notebook contains saved outputs')
    (root/'phase4_synthetic.ipynb').write_text(json.dumps(notebook,indent=2)+'\n',encoding='utf8')
    instructions='''Run the private synthetic holdout after freeze-v1.
Create a private Kaggle dataset from Phase4-Synthetic-Worker.zip. Name its slug rowsure-phase-4-synthetic.
Import phase4_synthetic.ipynb privately, attach that dataset, enable Internet and HF_TOKEN, and select GPU T4 x2.
Save Version and Save & Run All once. This makes 240 model calls over 120 synthetic pages.
Download reads.json and run.json from shard_out/0/. Keep both private.
The notebook requires the frozen Python, PyTorch and CUDA runtime and uses the frozen source commit.
Gold stays local. This package covers only the self-sealed synthetic holdout; real photos and natural/benchmark sets remain outside this release.
'''
    (root/'RUN.txt').write_text(instructions,encoding='utf8')
    with ZipFile(root/'Phase4-Kaggle-Handoff.zip','w',ZIP_DEFLATED) as z:
        for name in ('Phase4-Synthetic-Worker.zip','phase4_synthetic.ipynb','RUN.txt'):
            z.write(root/name,name)
    print(root/'Phase4-Kaggle-Handoff.zip')


if __name__=='__main__':
    main()
