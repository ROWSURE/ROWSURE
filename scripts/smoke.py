"""Runnable fixture → pipeline → decision → HTML smoke path."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rowsure.fakes import load_request_page  # noqa: E402
from rowsure.pipeline import fake_pipeline  # noqa: E402
from rowsure.review_page import render_decision  # noqa: E402


def main():
    request, page = load_request_page('common')
    decision = fake_pipeline('common').run(request, page, request.arm)
    assert decision.status == 'ACCEPT' and decision.value == '12,000'
    html = render_decision(request, page, decision).replace('src="fixtures/', 'src="../../fixtures/')
    target = ROOT / 'private/phase1/smoke.html'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding='utf-8')
    subprocess.run([sys.executable, str(ROOT/'evaluate.py'), '--mode','replay','--config',
                    str(ROOT/'configs/experiments.yaml'),'--split','smoke','--seed','7301'],
                   cwd=ROOT, check=True)
    print('Fake end-to-end smoke passed:', target)


if __name__ == '__main__':
    main()
