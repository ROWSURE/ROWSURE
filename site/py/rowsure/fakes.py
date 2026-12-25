"""Replay explicit fixture records for integration, never for unfamiliar pages."""
from pathlib import Path

from rowsure.contracts import Evidence, Page, Read, Request, Witness

FIXTURES = Path(__file__).resolve().parents[2] / 'fixtures'


def load_case(name):
    import json
    return json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))


def load_request_page(name):
    case = load_case(name)
    return Request.model_validate(case['request']), Page.model_validate(case['page'])


class FakeReader:
    def __init__(self, case):
        self.case = case

    def read(self, page, request, arm):
        return Read.model_validate(self.case['read'])


class FakeWitness:
    def __init__(self, case):
        self.case = case

    def extract(self, page, lang):
        return Witness.model_validate(self.case['witness'])


class FakeReconciler:
    def __init__(self, case):
        self.case = case

    def build(self, request, page, reads, witness, adapter):
        return Evidence.model_validate(self.case['evidence'])


def _align_provenance(record, request, page):
    return record.model_copy(
        update=dict(
            run_id=request.run_id,
            page_hash=page.page_hash,
            arm=request.arm,
            request_id=request.request_id,
        )
    )


class AlignedFakeReader(FakeReader):
    """FakeReader that binds fixture read records to an ingested page's provenance."""

    def read(self, page, request, arm):
        return _align_provenance(super().read(page, request, arm), request, page)


class AlignedFakeReconciler(FakeReconciler):
    """FakeReconciler that binds fixture evidence records to an ingested page's provenance."""

    def build(self, request, page, reads, witness, adapter):
        return _align_provenance(super().build(request, page, reads, witness, adapter), request, page)
