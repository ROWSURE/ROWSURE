"""Check tracked files for oversized artifacts and common credential formats."""
import re
import subprocess
from pathlib import Path


def main():
    paths = subprocess.check_output(['git','ls-files','-z']).decode().split('\0')
    patterns = [rb'hf_[A-Za-z0-9]{30,}', rb'gh[pousr]_[A-Za-z0-9]{30,}',
                rb'github_pat_[A-Za-z0-9_]{30,}', rb'"key"\s*:\s*"[a-f0-9]{32}"']
    for name in filter(None, paths):
        path=Path(name)
        if path.stat().st_size > 5*1024*1024:
            raise SystemExit(f'oversized file: {name}')
        if name.startswith('private/') or path.name in ('.env','kaggle.json'):
            raise SystemExit(f'private file: {name}')
        if any(re.search(pattern,path.read_bytes()) for pattern in patterns):
            raise SystemExit(f'credential pattern: {name}')


if __name__=='__main__':
    main()
