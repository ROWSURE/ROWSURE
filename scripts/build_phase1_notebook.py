"""Assemble a credential-free private Kaggle notebook from checked-in source."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    review = ROOT / 'private/phase1/hf-review'
    reviewed = {p.relative_to(review).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in review.rglob('*.py')}
    required = {'modeling_patram15.py', 'processing_patram15.py', 'configuration_patram15.py',
                'image_processing_patram15.py', 'video_processing_patram15.py',
                'vision_ops_patram15.py', 'examples/hf_examples.py'}
    if not required <= reviewed.keys():
        raise RuntimeError('reviewed Patram sources are incomplete')
    (ROOT / 'kaggle/reviewed_code_hashes.json').write_text(json.dumps(reviewed, indent=2)+'\n')
    install = '''import subprocess, sys
subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'transformers==4.57.6', 'accelerate==1.16.0', 'einops==0.8.2', 'huggingface-hub==0.36.2'])
import torch
print(sys.version, torch.__version__, torch.version.cuda, [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())])
assert torch.cuda.device_count() == 2 and all('T4' in torch.cuda.get_device_name(i) for i in range(2))
'''
    download = '''from kaggle_secrets import UserSecretsClient
from huggingface_hub import snapshot_download
from pathlib import Path
import os
token = UserSecretsClient().get_secret('HF_TOKEN')
snapshot = Path(snapshot_download('bharatgenai/Patram1.5-7B', revision='02bef1fe7f87ee19288aacca852a7314567e3d96', token=token, local_dir='/kaggle/temp/rowsure-patram'))
del token
os.environ.pop('HF_TOKEN', None)
os.environ['HF_HUB_OFFLINE'] = '1'
'''
    sources = (ROOT / 'src/rowsure/patram.py').read_text(encoding='utf-8') + '\n' + (
        ROOT / 'kaggle/phase1_runner.py').read_text(encoding='utf-8').replace(
            'from rowsure.patram import ask, hash_files, load, prepare\n', '')
    cells = [{'cell_type': 'code', 'execution_count': None, 'metadata': {}, 'outputs': [],
              'source': code.splitlines(keepends=True)} for code in (
                  install, download, sources, f'run_phase1(snapshot, {reviewed!r})\n')]
    notebook = {'cells': cells, 'metadata': {'kernelspec': {'display_name': 'Python 3',
                 'language': 'python', 'name': 'python3'}}, 'nbformat': 4, 'nbformat_minor': 4}
    name = 'phase1.ipynb'
    (ROOT / 'kaggle' / name).write_text(json.dumps(notebook, indent=1)+'\n', encoding='utf-8')
    upload = ROOT / 'private/kaggle-phase1'
    upload.mkdir(exist_ok=True)
    (upload / name).write_text(json.dumps(notebook, indent=1)+'\n', encoding='utf-8')
    metadata = {'id': os.environ['KAGGLE_USERNAME'] + '/rowsure-phase1-foundation', 'title': 'RowSure Phase1 Foundation',
                'code_file': name, 'language': 'python', 'kernel_type': 'notebook',
                'is_private': True, 'enable_gpu': True, 'enable_tpu': False,
                'enable_internet': True, 'dataset_sources': [], 'kernel_sources': [],
                'competition_sources': [], 'model_sources': []}
    (upload / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2)+'\n')


if __name__ == '__main__':
    main()
