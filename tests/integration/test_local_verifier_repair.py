import numpy as np
import pytest

from rowsure.adapters import column_key, has_currency, programme_matches, serial_column
from rowsure.arms import run
from rowsure.contracts import Box, Word
from rowsure.fault_inject import make_clean_case
from rowsure.locate import detect
from rowsure.reader import recover_primary
from rowsure.reconcile import select


def test_unique_table_title_normalization_and_single_table_fallback():
    q, _, _, w, *_ = make_clean_case(0, mode='specific')
    w.tables[0].title_text = 'o BTech Fee Structure (Rs.).'
    assert select(q, w, q.row, '(I) BTech Fee Structure (₹)')[0].table_id == 't1'
    w.tables[0].title_text = None
    candidate = w.cells[0].raw
    assert select(q, w, q.row, q.table_title, column=q.column, candidate=candidate)[0].table_id == 't1'
    with pytest.raises(ValueError, match='TABLE_NOT_UNIQUE'):
        select(q, w, q.row, q.table_title, column='Missing plan', candidate=candidate)
    w.tables.append(w.tables[0].model_copy(update={'table_id': 't2'}))
    assert select(q, w, q.row, q.table_title, column=q.column, candidate=candidate)[0].table_id == 't1'
    with pytest.raises(ValueError, match='TABLE_NOT_UNIQUE'):
        select(q, w, q.row, q.table_title, column=q.column, candidate='999')
    w.cells.append(w.cells[0].model_copy(update={'table_id': 't2', 'raw': '999'}))
    with pytest.raises(ValueError, match='TABLE_NOT_UNIQUE'):
        select(q, w, q.row, q.table_title, column=q.column, candidate=candidate)


def test_scope_aliases_and_ambiguous_currency():
    assert serial_column('S.No.')
    assert column_key('I Sem / General') == column_key('1st Semester — General')
    assert programme_matches('Except working professionals', 'All non-Executive')
    assert not programme_matches('Executive programmes', 'All non-Executive')
    assert has_currency('¥5.00 Lacs', 'INR')
    assert not has_currency('¥5000', 'INR')


def test_open_frame_still_requires_a_clean_target():
    q, page, read, w, *_ = make_clean_case(0)
    w.tables[0].flags = ['OPEN_SIDE', 'LABEL_REPEATED']
    assert run(q, page, {'B1': read}, w, 'S').status == 'ACCEPT'
    w.cells[0].flags = ['RULE_MISSING_IN_ROW']
    assert run(q, page, {'B1': read}, w, 'S').status == 'REVIEW'


def test_recovery_binds_unique_target_without_repairing_a_conflict_or_absence():
    q, _, read, _, value, *_ = make_clean_case(0, mode='specific')
    read.primary = q.column
    recovered = recover_primary(q, read)
    assert recovered.primary == value
    assert read.primary == q.column
    alternate = read.cells[0].model_copy(update={'raw': '99500'})
    conflict = read.model_copy(update={'cells': [*read.cells, alternate]})
    assert recover_primary(q, conflict) is conflict
    unnamed = alternate.model_copy(update={'column': None})
    ambiguous = read.model_copy(update={'cells': [*read.cells, unnamed]})
    assert recover_primary(q, ambiguous) is ambiguous
    absent = read.model_copy(update={'status': 'absent', 'primary': None})
    assert recover_primary(q, absent) is absent


@pytest.mark.parametrize('arm', ('S', 'U', 'I', 'F'))
def test_structured_projection_uses_physical_column_and_keeps_value_guard(arm):
    q, page, read, w, _, *_ = make_clean_case(0, mode='specific')
    q = q.model_copy(update={'column': 'Plan B'})
    target = read.cells[1]
    read = read.model_copy(update={'column': 'Plan B', 'title': 'Plan B',
                                  'cells': [target], 'primary': 'Plan B'})
    got = run(q, page, {'B1': read}, w, arm)
    assert got.value == target.raw and got.sources == [f'{q.page_id}/t1/r1/c2']
    w = w.model_copy(deep=True)
    w.cells[1].raw = '99500'
    assert run(q, page, {'B1': read}, w, arm).reasons == ['VALUE_CONFLICT']


def test_double_rules_and_ordinal_header_preserve_body_positions():
    pixels = np.full((300, 475), 255, dtype=np.uint8)
    xs, ys = (20, 130, 230, 330, 435), (30, 85, 115, 175, 230)
    for x in xs:
        pixels[ys[0]:ys[-1]+2, x:x+2] = 0
    for y in ys:
        pixels[y:y+1, xs[0]:xs[-1]+2] = 0
        pixels[y+3:y+4, xs[0]:xs[-1]+2] = 0
    words = [Word(bbox=Box(x0=x+12, x1=x+60, y0=y+8, y1=y+20), raw_text=text)
             for row, y in zip((('Fee','A','B','C'), ('','1','2','1 - 2 = 3'),
                                ('Rent','700','200','500'), ('Mess','600','100','500')), ys)
             for text, x in zip(row, xs) if text]
    tables, cells = detect(pixels, words)
    assert len(tables) == 1 and len(cells) == 6
    assert [(c.row, c.col, c.raw) for c in cells[:3]] == [('Rent','A','700'), ('Rent','B','200'), ('Rent','C','500')]
