"""Connect records and route module failures to a null REVIEW."""
from rowsure.contracts import Decision, Fault
from rowsure.fakes import FakeReader, FakeReconciler, FakeWitness, load_case
from rowsure.ingest import render
from rowsure.policy import decide


class Pipeline:
    def __init__(self, reader, witness, reconciler, config):
        self.reader = reader
        self.witness = witness
        self.reconciler = reconciler
        self.config = config

    def run(self, request, page, arm):
        meta = dict(run_id=request.run_id, page_hash=request.page_hash, arm=arm,
                    request_id=request.request_id)

        def review(reason):
            return Decision(**meta, status='REVIEW', value=None, reasons=[reason])

        def matches(record):
            return all(getattr(record, k) == getattr(request, k) for k in (
                'run_id', 'page_hash', 'arm', 'schema_version'
            )) and getattr(record, 'request_id', request.request_id) == request.request_id

        try:
            if arm != request.arm or not matches(page) or page.page_id != request.page_id:
                return review('PROVENANCE')
            read = self.reader.read(page, request, arm)
            witness = self.witness.extract(page, 'en')
            if not matches(read) or not matches(witness):
                return review('PROVENANCE')
            if read.fault or witness.fault or read.status == 'fault' or witness.status == 'not_run':
                return review('FAULT')
            evidence = self.reconciler.build(request, page, [read], witness, request.adapter)
            if not matches(evidence):
                return review('PROVENANCE')
            if request.mode == 'specific' and request.column is None:
                return review('NEED_COLUMN')
            return decide(evidence, self.config)
        except Exception:
            return review('MODULE_FAULT')


def fake_pipeline(name):
    case = load_case(name)
    return Pipeline(FakeReader(case), FakeWitness(case), FakeReconciler(case), {'allow_common': True})


def ingest_and_run(data: bytes, page_index: int, request, pipeline: Pipeline, arm, *,
                   output_dir='private/rendered', dpi=200, timeout=20):
    """Render raw document bytes into a Page and run the pipeline, routing ingest faults to REVIEW."""
    rendered = render(data, page_index, output_dir=output_dir, run_id=request.run_id,
                      arm=arm, dpi=dpi, timeout=timeout)
    if isinstance(rendered, Fault):
        return Decision(run_id=request.run_id, page_hash=request.page_hash, arm=arm,
                        request_id=request.request_id, status='REVIEW', value=None,
                        reasons=[rendered.code])
    aligned_request = request.model_copy(update=dict(
        page_id=rendered.page_id, page_hash=rendered.page_hash, arm=arm
    ))
    return pipeline.run(aligned_request, rendered, arm)
