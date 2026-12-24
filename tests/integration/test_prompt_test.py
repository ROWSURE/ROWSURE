"""Prompt test: fresh pages, HTML lookup, runner, notebook and scorer, with simulated model replies."""

import ast
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import ImageFont

from rowsure.contracts import Box, Request, Witness, Word
from rowsure.locate import locate
from rowsure.prompt_test import VARIANTS, load_tasks, run
from rowsure.runner import encode
from rowsure.table_html import lookup

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import prompt_test as cli  # noqa: E402
from build_prompt_test_notebook import notebook  # noqa: E402
from generator import prompt_pages  # noqa: E402


def _request(**kw):
    base = dict(run_id="r", page_hash="a" * 64, arm="F", request_id="q", page_id="p", adapter="campus_fee",
                mode="specific", programme="UG", row="Room rent", column="Plan B", basis="semester",
                currency="INR", table_title="UG fees", is_table_crop=False)
    return Request(**(base | kw))


ONE = ("<table><tr><th>Item</th><th>Plan A</th><th>Plan B</th></tr>"
       "<tr><td>Room rent advance</td><td>1,000</td><td>2,000</td></tr>"
       "<tr><td>Room rent</td><td>3,000</td><td>4,000</td></tr>"
       "<tr><td>Mess</td><td>5,000</td><td>5,000</td></tr>"
       "<tr><td>Water</td><td>700</td><td></td></tr></table>")


@pytest.mark.parametrize("change, status, primary", [
    ({}, "ok", "4,000"),
    (dict(row="Room"), "absent", None),
    (dict(row="Water"), "unclear", None),
    (dict(column="Plan C"), "unclear", None),
    (dict(mode="common", row="Mess", column=None), "ok", "5,000"),
    (dict(mode="common", column=None), "conflict", None),
    (dict(mode="common", row="Water", column=None), "unclear", None),
])
def test_html_lookup_is_exact(change, status, primary):
    fields, fenced = lookup(f"```html\n{ONE}\n```", _request(**change))
    assert (fields["status"], fields["primary"], fenced) == (status, primary, True)


def test_html_lookup_merged_headings_and_table_choice():
    merged = ("<table><caption>UG fees</caption><tr><th rowspan='2'>Item</th><th colspan='2'>Old</th></tr>"
              "<tr><th>Plan A</th><th>Plan B</th></tr><tr><td>Room rent</td><td>3,000</td><td>4,000</td></tr></table>")
    fields, _ = lookup(merged, _request())
    assert fields["cells"][1]["header_path"] == ["Old", "Plan B"] and fields["primary"] == "4,000"
    pair = f"<p>PG fees</p>{ONE.replace('4,000', '9,000')}<p>UG fees</p>{ONE}"
    assert lookup(pair, _request())[0]["primary"] == "4,000"
    assert lookup(ONE + ONE, _request())[0]["status"] == "ambiguous"
    assert lookup(f"<p>PG fees</p>{ONE}", _request())[0]["status"] == "ambiguous"
    twice = ONE.replace("Room rent advance", "Room rent")
    assert lookup(twice, _request())[0]["status"] == "ambiguous"


@pytest.mark.parametrize("bad", [
    "4,000", ONE[:-20], ONE.replace("<td>1,000</td>", ""),
    ONE.replace("<td>1,000</td>", "<td><table></table></td>"),
    ONE.replace("<th>Plan A</th>", "<th></th>"),
    "<table><tr><td>Room rent</td><td>4,000</td></tr></table>",
])
def test_html_lookup_refuses_irregular_tables(bad):
    with pytest.raises(ValueError):
        lookup(bad, _request())


@pytest.fixture(scope="module")
def batch(tmp_path_factory):
    # Linux CI has no Arial. Any scalable font exercises the same code.
    original = ImageFont.truetype

    def truetype(font=None, size=10, *args, **kwargs):
        try:
            return original(font, size, *args, **kwargs)
        except OSError:
            if not isinstance(font, str):
                raise  # Pillow loads its own default font through this function too.
            return ImageFont.load_default(size)

    ImageFont.truetype = truetype
    try:
        root = tmp_path_factory.mktemp("prompt") / "batch"
        prompt_pages.make_batch(root)
    finally:
        ImageFont.truetype = original
    return root


def _ideal(batch):
    """Replies an ideal model would give, looked up from the private key by prompt text."""
    pairs, _ = load_tasks(batch / "worker")
    key = {k["gold"]["request_id"]: k for k in json.loads((batch / "key/key.json").read_bytes())}
    records = {}
    for layout in prompt_pages.LAYOUTS:
        for index in range(6):
            page_id = prompt_pages._digest(f"{prompt_pages.SEED}/{layout}/{index}/page")
            records[page_id] = prompt_pages.make_record(layout, index)

    def ask(processor, model, image, prompt, cap, spoil=False):
        page_id = Path(image.filename).stem
        calls.append((page_id, prompt))
        table = records[page_id]["tables"][-1]
        if prompt.startswith("Parse this table"):
            body = "".join("<tr><td>" + "</td><td>".join([r["label"], *(v or "" for v in r["values"])]) + "</td></tr>"
                           for r in table["rows"])
            text = "<table><tr><th>" + "</th><th>".join(["Particulars", *table["columns"]]) + f"</th></tr>{body}</table>"
        else:
            hits = [q for q, _ in pairs if q.page_id == page_id and f'"{q.row}"' in prompt
                    and (f'"{q.column}"' in prompt if q.column else "every" in prompt or '"common"' in prompt)]
            item = key[hits[0].request_id]
            gold = item["gold"]
            if "JSON" not in prompt:
                text = gold["value"] or "ABSENT"
            else:
                values = item["row_values"]
                text = json.dumps(dict(
                    status="ok" if gold["answerable"] else "absent" if values is None else "unclear",
                    title=hits[0].table_title, row=hits[0].row, column=hits[0].column, basis="semester",
                    currency="INR", primary=gold["value"],
                    cells=[dict(column=c, raw=v, note=None) for c, v in zip(item["columns"], values or [])]))
        return dict(raw_text=text, hit_cap=False, n_in_tokens=9, n_out_tokens=9, elapsed_seconds=1.0,
                    token_scores=[], fault=None)

    calls = []
    return ask, calls


def _witnesses(batch):
    words = json.loads((batch / "key/words.json").read_bytes())
    out = {}
    for _, page in load_tasks(batch / "worker")[0]:
        w = Witness(run_id=page.run_id, page_hash=page.page_hash, arm="F", engine="drawn", engine_version="0",
                    box_level="word", confidence_scale="0-100", status="read",
                    raw_text=" ".join(t for t, _ in words[page.page_id]),
                    words=[Word(raw_text=t, bbox=Box(**dict(zip(("x0", "y0", "x1", "y1"), map(float, b)))))
                           for t, b in words[page.page_id]])
        out[page.page_id] = dict(witness=locate(page, w).model_dump(), seconds=0.1)
    return out


def test_pages_are_fresh_balanced_and_label_free(batch):
    tasks = json.loads((batch / "worker/tasks.json").read_bytes())
    key = json.loads((batch / "key/key.json").read_bytes())
    assert len(tasks) == len(key) == 72 and len({t["page"]["page_hash"] for t in tasks}) == 24
    assert sum(k["gold"]["answerable"] for k in key) == 56
    assert sum(k["row_values"] is None for k in key) == 8
    assert sum(t["request"]["mode"] == "common" for t in tasks) == 12
    assert {t.keys() == {"page", "request"} for t in tasks} == {True}
    names = {p.name for p in (batch / "worker").rglob("*")}
    assert names == {"pages", "tasks.json", *(f"{t['page']['page_id']}.png" for t in tasks)}


def _zip(path, out):
    with ZipFile(path, "w") as z:
        for f in out.glob("*.json"):
            z.write(f, f.name)
    return path


def test_ideal_replies_flow_from_runner_to_report(batch, tmp_path):
    ask, calls = _ideal(batch)
    run(batch / "worker", tmp_path / "out", None, None, dict(t=1), ask_fn=ask,
        prompt_dir=ROOT / "prompts", log=lambda *_: None)
    # HTML needs one call per page. The 12 common requests share one direct prompt.
    assert len(calls) == 3 * 72 + 60 + 24
    # A restart reuses every saved read.
    before = len(calls)
    run(batch / "worker", tmp_path / "out", None, None, dict(t=1), ask_fn=ask,
        prompt_dir=ROOT / "prompts", log=lambda *_: None)
    assert len(calls) == before
    (tmp_path / "out/witnesses.json").write_bytes(encode(_witnesses(batch)))
    report = cli.score(batch, _zip(tmp_path / "r.zip", tmp_path / "out"), tmp_path / "report.json")
    for name in VARIANTS:
        r = report["reading"][name]
        assert (r["right"], r["wrong"], r["fault"]) == (56, 0, 0), name
        if VARIANTS[name][0] == "B1":
            assert (r["full"], r["absent"]) == (64, 8), name
            assert report["arms"][name]["F"] == report["arms"]["perfect"]["F"], name
    # The merged-heading layout is unsupported, so the ceiling is the other three layouts.
    assert report["arms"]["perfect"]["F"]["right"] == 42
    assert all(t["wrong"] == 0 for t in report["arms"]["perfect"].values())


def test_scorer_rejects_incomplete_or_foreign_results(batch, tmp_path):
    ask, _ = _ideal(batch)
    out = tmp_path / "out"
    run(batch / "worker", out, None, None, {}, ask_fn=ask, prompt_dir=ROOT / "prompts", log=lambda *_: None)
    rows = json.loads((out / "reads_block_html.json").read_bytes())
    (out / "reads_block_html.json").write_bytes(encode(rows[1:]))
    with pytest.raises(ValueError, match="missing"):
        cli.score(batch, _zip(tmp_path / "a.zip", out), tmp_path / "x.json")
    meta = json.loads((out / "run.json").read_bytes())
    meta["settings"]["tasks_sha256"] = "0" * 64
    (out / "run.json").write_bytes(encode(meta))
    with pytest.raises(ValueError, match="different page pack"):
        cli.score(batch, _zip(tmp_path / "b.zip", out), tmp_path / "x.json")


def test_section_7_prompt_rule():
    def table(**changes):
        base = dict(requests=72, right=20, fault=2, cap=0, seconds=100)
        return {n: base | changes.get(n, {}) for n in ("direct", "block_json", "block_table_candidate", "block_html")}

    assert cli.pick_prompt(table(block_html=dict(right=22))) == "block_json"
    assert cli.pick_prompt(table(block_html=dict(right=23))) == "block_html"
    assert cli.pick_prompt(table(block_html=dict(right=19, fault=1))) == "block_html"
    assert cli.pick_prompt(table(block_html=dict(right=40, seconds=151))) == "block_json"
    assert cli.pick_prompt(table(block_html=dict(right=40, cap=8))) == "block_json"
    both = table(block_html=dict(right=40), block_table_candidate=dict(right=41))
    assert cli.pick_prompt(both) == "block_table_candidate"


def test_warns_when_the_chosen_prompt_is_unsafe_or_unusable():
    reading = {n: dict(wrong=w) for n, w in (("block_json", 4), ("block_html", 1), ("direct", 0))}
    tables = {n: dict(O=dict(right=40, wrong=0), S=dict(right=r, wrong=0), F=dict(right=r, wrong=w))
              for n, r, w in (("block_json", 9, 2), ("block_html", 42, 0))}
    unsafe, unusable = cli.warnings("block_json", reading, tables)
    assert "block_html" in unsafe and "direct" not in unsafe
    assert "block_html" in unusable
    assert cli.warnings("block_html", reading, tables) == []


def test_notebook_matches_builder_and_compiles():
    raw = json.loads((ROOT / "kaggle/prompt_test.ipynb").read_text(encoding="utf-8"))
    assert raw == notebook()
    for cell in raw["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []
            ast.parse("".join(cell["source"]))
