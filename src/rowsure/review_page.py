"""Minimal static fixture review interface."""
from html import escape


def render_decision(request, page, decision):
    rows = ''.join(f'<li>{escape(reason)}</li>' for reason in decision.reasons)
    sources = ''.join(f'<li>{escape(source)}</li>' for source in decision.sources)
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>RowSure fixture demo</title>
<style>body{{font:16px system-ui;max-width:960px;margin:40px auto;padding:20px;background:#f4f6f8;color:#14263b}}main{{background:white;padding:24px;border-radius:12px}}img{{width:100%;border:1px solid #abb7c2}}strong{{font-size:28px}}</style>
<main><h1>RowSure</h1><p>Fixture replay · {escape(request.mode)}</p><img alt="Synthetic fee notice" src="{escape(page.image_path)}">
<h2>Decision</h2><strong>{decision.status}</strong><p>{escape(decision.value or 'No value released')}</p>
<ul>{rows}</ul><h3>Sources</h3><ul>{sources}</ul></main></html>'''
