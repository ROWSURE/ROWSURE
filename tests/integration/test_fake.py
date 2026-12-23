import hashlib
from pathlib import Path

import pytest

from rowsure.fakes import load_case, load_request_page
from rowsure.pipeline import fake_pipeline
from rowsure.review_page import render_decision


@pytest.mark.parametrize('name', ['common','specific','row','question','fault','absent','need_column','nit_b5'])
def test_fixture_pipeline(name):
    request, page = load_request_page(name)
    expected = load_case(name)['decision']
    assert hashlib.sha256(Path(page.image_path).read_bytes()).hexdigest() == page.page_hash
    decision = fake_pipeline(name).run(request, page, request.arm)
    assert decision.status == expected['status']
    assert decision.value == expected['value']
    assert decision.sources == expected['sources']
    assert decision.status in render_decision(request, page, decision)


def test_provenance():
    request, page = load_request_page('common')
    decision = fake_pipeline('common').run(request, page.model_copy(update={'page_hash':'0'*64}), 'F')
    assert decision.value is None and decision.reasons == ['PROVENANCE']
