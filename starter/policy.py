"""Pure policy experiment. Inputs are validated evidence, NEVER raw model JSON.
The upstream image, section, request, notes and alignment gates are NOT implemented.
No confidence, accuracy or safety claim follows from a passing fixture.
"""
from dataclasses import dataclass
from typing import Literal
import re

@dataclass(frozen=True)
class Slot:
    # A physical address from the visible document, never a value-based join.
    address: str
    patram: str | None
    witness: str | None
    unit: str
    period: str
    supported: bool = False  # set explicitly by the fixture builder or validated adapter

@dataclass(frozen=True)
class Evidence:
    # slots = union of relevant physical addresses across all kept readings
    slots: tuple[Slot, ...]
    # one tuple per interpretation, one or more applicable slots per tuple
    worlds: tuple[tuple[str, ...], ...]
    primary: str | None
    primary_addresses: tuple[str, ...]
    mode: Literal["specific","common"]
    complete: bool
    clear_scope: bool
    hard_conflict: bool
    fault: bool
    # dual absence means complete inventory, explicit absence on both paths
    dual_absence: bool

@dataclass(frozen=True)
class Result:
    status: str
    value: str | None
    reason: str
    sources: tuple[str, ...] = ()

# Subset grammar for the toy experiment, amounts without signs or grouping.
def amount(v):
    return type(v) is str and bool(re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{2})?", v))

def decide(e: Evidence, allow_common=True) -> Result:
    def hold(r):
        return Result("REVIEW", None, r)
    if e.fault is not False:
        return hold("FAULT")
    if e.hard_conflict is not False or e.clear_scope is not True:
        return hold("CONFLICT_OR_SCOPE")
    if e.complete is not True:
        return hold("OPEN_SCOPE")
    if e.mode not in ("specific","common") or type(e.dual_absence) is not bool:
        return hold("CONTRACT")
    if e.dual_absence:
        if e.primary is None and not e.slots and not e.worlds and not e.primary_addresses:
            return Result("ABSTAIN", None, "ABSENT")
        return hold("CONFLICTING_ABSENCE")
    if not e.worlds or len(e.worlds)>32 or not (1<=len(e.slots)<=16):
        return hold("NO_OR_EXCESS_EVIDENCE")
    ids = [s.address for s in e.slots]
    if any(type(k) is not str or not k.strip() for k in ids) or len(ids)!=len(set(ids)):
        return hold("ADDRESS")
    if any(not w or len(w)!=len(set(w)) for w in e.worlds):
        return hold("UNKNOWN_WORLD")
    targets = set().union(*e.worlds)
    if targets!=set(ids):
        return hold("UNACCOUNTED_SLOT")
    if e.mode=="specific" and (len(targets)!=1 or any(len(w)!=1 for w in e.worlds)):
        return hold("ROLE_UNCERTAIN")
    if e.mode=="common" and (len(targets)<2 or len({x.rsplit("/",1)[0] for x in targets})!=1):
        return hold("NEED_DISTINCT_COLUMNS")
    if not allow_common and len(targets)>1:
        return hold("UNIQUE_ONLY")
    if any(s.supported is not True or not amount(s.patram) or s.patram!=s.witness
           or s.unit!="INR" or s.period not in ("admission","semester","year") for s in e.slots):
        return hold("UNSUPPORTED")
    keys={(s.patram,s.unit,s.period) for s in e.slots}
    if len(keys)!=1:
        return hold("DISTINCT_OUTCOMES")
    if not amount(e.primary) or e.primary!=e.slots[0].patram:
        return hold("NO_PRIMARY_MATCH")
    if set(e.primary_addresses)!=targets or len(e.primary_addresses)!=len(targets):
        return hold("SOURCE_MISMATCH")
    return Result("ACCEPT",e.primary,"COMMON" if len(targets)>1 else "BOUND",tuple(sorted(targets)))
