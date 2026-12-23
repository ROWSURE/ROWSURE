import pytest
from pydantic import ValidationError

from rowsure.amounts import campus_fee, generic_lookup
from rowsure.contracts import RECORD_TYPES, Decision, Read, Request, Witness
from rowsure.fakes import load_case


@pytest.mark.parametrize('name', ['common','specific','row','question','fault','absent','need_column','nit_b5'])
def test_records(name):
    case = load_case(name)
    for record in RECORD_TYPES:
        item = record.model_validate(case[record.__name__.lower()])
        assert item == record.model_validate_json(item.model_dump_json())


def test_contract_fixes():
    case = load_case('need_column')
    assert Request.model_validate(case['request']).column is None
    case['read']['cells'][0]['column'] = None
    assert Read.model_validate(case['read']).cells[0].column is None
    assert Request.model_validate(load_case('question')['request']).programme is None
    case['decision']['value'] = '123'
    with pytest.raises(ValidationError):
        Decision.model_validate(case['decision'])
    case['request']['unexpected'] = True
    with pytest.raises(ValidationError):
        Request.model_validate(case['request'])


def test_amount_grammar():
    for value in ('50500', '50,500', '50,500.00', '50,500/-', '₹50,500'):
        assert campus_fee(value) == 5050000
    assert campus_fee('1,56,055') == 15605500
    for value in ('Nil', '-', '', '00', '1,2,3', '4.00/-', '-20', '₹ 1.234'):
        assert campus_fee(value) is None
    assert generic_lookup('81.737') != generic_lookup('81,737')
    assert generic_lookup('(624.6)')[0] < 0
    assert generic_lookup('$15.5')[1] == '$'
    assert generic_lookup('2.5%')[1] == '%'


def test_ocr_engines():
    from pathlib import Path
    assert Witness.model_validate_json(Path('fixtures/tesserocr_witness.json').read_text()).engine == 'tesserocr'
