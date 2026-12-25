"""Versioned records exchanged between modules. Gold is used only by scoring."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Arm = Literal['B0', 'B1', 'O', 'S', 'U', 'I', 'F', 'G']
Mode = Literal['specific', 'common', 'row', 'question']
Status = Literal['ACCEPT', 'REVIEW', 'ABSTAIN']
Flag = Literal['EDGE', 'OPEN_SIDE', 'RULE_MISSING_IN_ROW', 'TWO_TOKENS', 'INK_OUTSIDE',
               'NO_GRID', 'COUNT_MISMATCH', 'PATH_NOT_UNIQUE', 'LABEL_REPEATED']
Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Positive = Annotated[int, Field(gt=0)]
Nonnegative = Annotated[int, Field(ge=0)]
Digest = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
Text = Annotated[str, Field(min_length=1)]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid', allow_inf_nan=False)


class Fault(Strict):
    code: Text
    detail: str = ''


class Record(Strict):
    schema_version: Literal['1'] = '1'
    run_id: Text
    page_hash: Digest
    arm: Arm


class Box(Strict):
    x0: float
    y0: float
    x1: float
    y1: float

    @model_validator(mode='after')
    def validate_extent(self):
        if self.x0 < 0 or self.y0 < 0 or self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError('invalid pixel box')
        return self


class Page(Record):
    page_id: Text
    source_sha256: Digest
    page_index: Nonnegative
    image_path: Text
    width: Positive
    height: Positive
    dpi: Positive
    transform: list[float] = Field(min_length=6, max_length=6)


class Request(Record):
    request_id: Text
    page_id: Text
    adapter: Literal['campus_fee', 'generic_lookup']
    mode: Mode
    programme: Text | None = None
    row: Text | None = None
    column: Text | None = None
    basis: Text | None = None
    currency: Text | None = None
    question: Text | None = None
    table_title: Text | None = None
    is_table_crop: bool

    @model_validator(mode='after')
    def validate_task(self):
        if not (self.question or self.row):
            raise ValueError('row or question required')
        if self.adapter == 'campus_fee':
            if self.mode not in ('specific', 'common') or not all(
                (self.programme, self.row, self.basis, self.currency)
            ):
                raise ValueError('campus fee requires programme, row, basis and currency')
        if self.mode == 'common' and self.column is not None:
            raise ValueError('common mode cannot specify a column')
        if self.mode == 'question' and not self.question:
            raise ValueError('question mode requires question')
        return self


class ReadCell(Strict):
    column: Text | None
    raw: str | None
    note: str | None
    header_path: list[str] = Field(default_factory=list)
    scale_text: str | None = None
    sign: Literal['positive', 'negative', 'zero'] | None = None


class TokenScore(Strict):
    token_id: Nonnegative
    probability: Probability
    char_start: Nonnegative | None = None
    char_end: Nonnegative | None = None


class Read(Record):
    request_id: Text
    prompt_id: Text
    status: Literal['ok', 'absent', 'unclear', 'conflict', 'ambiguous', 'fault']
    title: str | None = None
    row: str | None = None
    column: str | None = None
    basis: str | None = None
    currency: str | None = None
    cells: list[ReadCell] = Field(default_factory=list)
    primary: str | None = None
    raw_text: str | None = None
    token_scores: list[TokenScore] | None = None
    marks: list[str] | None = None
    table_html: str | None = None
    native_abstain: bool | None = None
    fence_stripped: bool | None = None
    hit_cap: bool | None = None
    n_in_tokens: Nonnegative | None = None
    n_out_tokens: Nonnegative | None = None
    elapsed_seconds: Annotated[float, Field(ge=0)] | None = None
    origin: Literal['model', 'injected']
    fault: Fault | None = None

    @model_validator(mode='after')
    def validate_fault(self):
        if (self.status == 'fault') != (self.fault is not None):
            raise ValueError('fault status and fault detail must agree')
        if self.hit_cap and self.status != 'fault':
            raise ValueError('truncated read is a fault')
        return self


class Word(Strict):
    bbox: Box
    raw_text: str
    confidence: float | None = None
    confidence_scale: Literal['0-1', '0-100'] | None = None


class WitnessTable(Strict):
    table_id: Text
    bbox: Box
    title_text: str | None = None
    rules_x: list[float] | None = None
    n_cols_rules: Nonnegative | None = None
    n_cols_gutters: Nonnegative | None = None
    n_cols_amount: Nonnegative | None = None
    flags: list[Flag] = Field(default_factory=list)


class WitnessCell(Strict):
    table_id: Text
    row: str | None = None
    col: str | None = None
    bbox: Box
    raw: str | None = None
    header_path: list[str] = Field(default_factory=list)
    section: str | None = None
    flags: list[Flag] = Field(default_factory=list)


class Witness(Record):
    engine: Text
    engine_version: Text
    model_sha256: Digest | None = None
    box_level: Literal['word', 'line', 'cell']
    raw_text: str | None = None
    confidence: float | None = None
    confidence_scale: Literal['0-1', '0-100'] | None = None
    status: Literal['read', 'empty', 'unreadable', 'not_run']
    words: list[Word] = Field(default_factory=list)
    tables: list[WitnessTable] = Field(default_factory=list)
    cells: list[WitnessCell] = Field(default_factory=list)
    fault: Fault | None = None


class PrintedValue(Strict):
    raw: Text
    scale_text: str | None = None
    sign: Literal['positive', 'negative', 'zero'] | None = None


class Slot(Strict):
    address: Text
    bbox: Box
    patram: str | None
    witness: str | None
    column: str | None
    unit: str | None
    period: str | None
    supported: bool
    header_path: list[str] = Field(default_factory=list)
    comparable_kind: str | None = None


class Evidence(Record):
    request_id: Text
    mode: Mode
    adapter: Literal['campus_fee', 'generic_lookup']
    slots: list[Slot]
    worlds: list[list[str]]
    primary: str | None
    primary_addresses: list[str]
    closure: Literal['CLOSED', 'OPEN']
    closure_basis: Literal['LINES_AND_GAPS', 'GAPS_ONLY'] | None = None
    closure_reasons: list[str] = Field(default_factory=list)
    n_cols_reader: Nonnegative | None = None
    second_value: str | None = None
    readings_agree: bool | None = None
    value_min_prob: Probability | None = None
    marks: list[str] | None = None
    support: Literal['SAME_VALUE', 'SEPARATOR_RULE', 'CONFLICT', 'UNREADABLE'] | None = None
    clear_scope: bool
    hard_conflict: bool
    dual_absence: bool
    need_column: bool = False
    is_table_crop: bool = False
    fault: Fault | None = None


class Decision(Record):
    request_id: Text
    status: Status
    value: Text | None
    reasons: list[Text] = Field(min_length=1)
    sources: list[Text] = Field(default_factory=list)

    @model_validator(mode='after')
    def validate_release(self):
        if self.status == 'ACCEPT':
            if self.value is None or not self.sources or len(set(self.sources)) != len(self.sources):
                raise ValueError('ACCEPT requires a value and distinct sources')
        elif self.value is not None:
            raise ValueError('non-ACCEPT decisions have null values')
        return self


class Resolution(Record):
    request_id: Text
    decision_id: Text
    action: Literal['manual', 'unresolved']
    expected_version: Nonnegative
    value: str | None

    @model_validator(mode='after')
    def validate_action(self):
        if (self.action == 'manual') != bool(self.value):
            raise ValueError('manual resolution requires a value')
        return self


class Gold(Record):
    request_id: Text
    truth_source: Literal['double', 'generator_plus_key', 'published', 'single_verified']
    readable: bool
    family_id: Text
    parent_id: Text
    source_cell: list[str]
    value: str | None
    answerable: bool


RECORD_TYPES = (Page, Request, Read, Witness, Evidence, Decision, Resolution, Gold)
