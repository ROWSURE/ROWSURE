"""Connect records and route module failures to a null REVIEW."""
import json
from pathlib import Path

from rowsure.contracts import Decision, Fault, Read
from rowsure.fakes import FakeReader, FakeReconciler, FakeWitness, _align_provenance, load_case
from rowsure.ingest import render
from rowsure.policy import decide
from rowsure.reconcile import RealReconciler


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


class SavedReader:
    """Reader that replays precomputed Read records from memory or a JSON file."""

    def __init__(self, reads, *, align_provenance=False):
        self.align_provenance = align_provenance
        self._by_arm = {}
        self._by_request = {}
        if isinstance(reads, (str, Path)):
            reads = json.loads(Path(reads).read_text(encoding='utf-8'))
        items = reads if isinstance(reads, list) else (
            [reads] if isinstance(reads, Read) or ('request_id' in reads and 'prompt_id' in reads)
            else list(reads.values())
        )
        for item in items:
            record = Read.model_validate(item)
            self._by_arm[(record.request_id, record.arm)] = record
            self._by_request.setdefault(record.request_id, record)

    def read(self, page, request, arm):
        record = self._by_arm.get((request.request_id, arm)) or self._by_request.get(request.request_id)
        if record is None:
            raise KeyError(f'missing saved read for {request.request_id} ({arm})')
        return _align_provenance(record, request, page) if self.align_provenance else record


def saved_pipeline(reads, witness, config=None, *, align_provenance=False):
    """Build a Pipeline using SavedReader, the given witness, and RealReconciler."""
    return Pipeline(
        SavedReader(reads, align_provenance=align_provenance),
        witness,
        RealReconciler(),
        config if config is not None else {'allow_common': True},
    )
