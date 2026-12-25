"""Preserve the disclosed gold provenance and frozen GPU runtime."""
from pathlib import Path

from rowsure.contracts import Gold
from rowsure.freeze import build_freeze_record, seal_gold
from rowsure.fakes import load_case


def test_single_verified_gold_seals_with_explicit_provenance():
    original=load_case('specific')['gold']
    record=Gold.model_validate(dict(original,truth_source='single_verified'))
    assert record.truth_source=='single_verified'
    assert seal_gold([record])!=seal_gold([Gold.model_validate(original)])


def test_freeze_retains_reported_runtime_and_protocol():
    runtime=dict(python='3.13.16',torch='2.11.0+cu130',cuda='13.0',devices=['Tesla T4','Tesla T4'])
    protocol=dict(annotation='single audited pass',bf16_parity='dropped',seal='self-sealed')
    record=build_freeze_record(shipped_arm='S',gold_sha256='a'*64,
                              reported_runtime=runtime,protocol=protocol,
                              root=Path(__file__).resolve().parents[2])
    assert record['environment']['reported_gpu_runtime']==runtime
    assert record['protocol']==protocol
    assert len(record['policy_sha256'])==64
