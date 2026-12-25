"""Two-panel review and study web interface with strict HTML escaping."""
from html import escape


def _esc(value):
    return escape(str(value), quote=True)


def _box_overlays(boxes):
    if not boxes:
        return ""
    items = []
    idx = 1
    for kind, color in (("tables", "#1f6feb"), ("cells", "#d97706")):
        for entry in boxes.get(kind, []):
            b = entry["bbox"]
            x, y = float(b["x0"]), float(b["y0"])
            w, h = max(1.0, float(b["x1"]) - x), max(1.0, float(b["y1"]) - y)
            label = entry.get("col") or entry.get("title_text") or entry.get("table_id") or kind
            items.append(
                f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" '
                f'stroke="{color}" stroke-width="2"/>'
                f'<text x="{x + 3}" y="{max(14.0, y + 14)}" fill="{color}" '
                f'font-size="12" font-weight="700">#{idx} {_esc(label)}</text></g>'
            )
            idx += 1
    return "".join(items)


def _page_panel(page, boxes=None, preview_url=None):
    src = preview_url or page.image_path
    overlays = _box_overlays(boxes)
    svg = (
        f'<svg viewBox="0 0 {page.width} {page.height}" '
        f'style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none">'
        f"{overlays}</svg>"
        if overlays
        else ""
    )
    return (
        '<section class="panel left">'
        '<div style="position:relative;display:inline-block;width:100%">'
        f'<img alt="Document page preview" src="{_esc(src)}" '
        'style="display:block;width:100%;height:auto;border:1px solid #cbd5e1">'
        f"{svg}</div></section>"
    )


def render_decision(
    request,
    page,
    decision,
    *,
    boxes=None,
    mode="REPLAY",
    resolutions=None,
    preview_url=None,
):
    """Render the two-panel RowSure decision and human review interface."""
    rows = "".join(f"<li>{_esc(reason)}</li>" for reason in decision.reasons)
    sources = "".join(f"<li><code>{_esc(source)}</code></li>" for source in decision.sources)
    res_items = "".join(
        f"<li>{_esc(r.get('action'))}: {_esc(r.get('value') or 'unresolved')}</li>"
        for r in (resolutions or [])
    )
    badge = "LIVE" if str(mode).upper() == "LIVE" else "REPLAY"
    badge_bg = "#15803d" if badge == "LIVE" else "#1d4ed8"
    q_text = request.question or f"{request.programme or ''} · {request.row or ''} ({request.column or 'common'})"
    review_form = ""
    if decision.status == "REVIEW":
        review_form = (
            '<form method="post" class="review-form">'
            '<label>Observed amount or heading: '
            '<input name="value" type="text" maxlength="80" placeholder="e.g. 12000"></label>'
            '<button type="submit" name="action" value="manual">Submit Manual</button>'
            '<button type="submit" name="action" value="unresolved">Mark Unresolved</button>'
            "</form>"
        )
    left = _page_panel(page, boxes=boxes, preview_url=preview_url)
    return (
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
        "<title>RowSure Review</title>"
        "<style>"
        "body{font:15px system-ui;margin:24px auto;max-width:1280px;padding:0 16px;background:#f8fafc;color:#0f172a}"
        ".grid{display:grid;grid-template-columns:1.2fr 1fr;gap:20px;align-items:start}"
        ".panel{background:#fff;padding:20px;border-radius:10px;border:1px solid #e2e8f0}"
        ".badge{display:inline-block;padding:3px 10px;border-radius:999px;color:#fff;font-weight:700;font-size:12px}"
        "strong.status{font-size:26px;display:block;margin:8px 0}"
        ".review-form{margin-top:16px;display:grid;gap:8px}"
        "</style>"
        f'<header style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">'
        f"<h1>RowSure</h1>"
        f'<span class="badge" style="background:{badge_bg}">{badge}</span>'
        "</header>"
        f'<main class="grid">{left}'
        '<section class="panel right">'
        f"<p><strong>Task:</strong> {_esc(q_text)} · <em>{_esc(request.mode)}</em></p>"
        f'<h2>Decision</h2><strong class="status">{_esc(decision.status)}</strong>'
        f"<p>{_esc(decision.value or 'No value released')}</p>"
        f"<h3>Reasons</h3><ul>{rows}</ul>"
        f"<h3>Sources</h3><ul>{sources}</ul>"
        f"{f'<h3>Resolutions</h3><ul>{res_items}</ul>' if res_items else ''}"
        f"{review_form}"
        "</section></main></html>"
    )


def render_study_screen(
    request,
    page,
    decision,
    *,
    screen="page_only",
    boxes=None,
    preview_url=None,
):
    """Render one of the two anonymous study screens (page_only or rowsure)."""
    if screen not in ("page_only", "rowsure"):
        raise ValueError("screen must be 'page_only' or 'rowsure'")
    if screen == "rowsure":
        return render_decision(
            request, page, decision, boxes=boxes, mode="REPLAY", preview_url=preview_url
        )
    q_text = request.question or f"{request.programme or ''} · {request.row or ''} ({request.column or 'common'})"
    left = _page_panel(page, boxes=None, preview_url=preview_url)
    return (
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
        "<title>RowSure Study · Page Only</title>"
        "<style>"
        "body{font:15px system-ui;margin:24px auto;max-width:1200px;padding:0 16px;background:#f8fafc;color:#0f172a}"
        ".grid{display:grid;grid-template-columns:1.2fr 1fr;gap:20px;align-items:start}"
        ".panel{background:#fff;padding:20px;border-radius:10px;border:1px solid #e2e8f0}"
        "</style>"
        '<header style="margin-bottom:16px"><h1>RowSure Study · Page Only</h1></header>'
        f'<main class="grid">{left}'
        '<section class="panel right">'
        f"<p><strong>Question:</strong> {_esc(q_text)}</p>"
        '<form method="post" data-study-screen="page_only">'
        '<label>Printed amount: <input name="answer" type="text" maxlength="80"></label>'
        '<button type="submit">Submit Answer</button>'
        "</form></section></main></html>"
    )
