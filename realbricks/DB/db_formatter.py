import json
from datetime import datetime, date
from decimal import Decimal

from rich.console import Console
from rich.table import Table
from rich.syntax import Syntax

console = Console()

import html
import webbrowser
from pathlib import Path

_CSS = """
body{font-family:Segoe UI,Arial,sans-serif;margin:16px;background:#fff;color:#222}
h3{margin:0 0 8px}
.wrap{overflow:auto;max-height:85vh;border:1px solid #ccc}
table{border-collapse:collapse;font-size:13px;white-space:nowrap}
th{position:sticky;top:0;background:#8a97ad;color:#fff;text-align:left;
   padding:6px 10px;border:1px solid #ccc}
th small{display:block;font-weight:normal;opacity:.85}
td{padding:4px 10px;border:1px solid #ddd}
tr:nth-child(even) td{background:#f6f8fb}
td.num{text-align:right}
td.null{color:#999;font-style:italic}
"""


def to_html(rows: list, title="DB Results") -> str:
    if not rows:
        return f"<h3>{html.escape(title)}</h3><p>No rows returned</p>"

    cols = list(rows[0].keys())
    types = {c: type(next((r[c] for r in rows if r[c] is not None), None)).__name__
             for c in cols}

    head = "".join(
        f"<th>{html.escape(c)}<small>{html.escape(types[c])}</small></th>" for c in cols
    )
    body = []
    for r in rows:
        cells = []
        for c in cols:
            v = r[c]
            if v is None:
                cells.append('<td class="null">[null]</td>')
            elif isinstance(v, (int, float, Decimal)):
                cells.append(f'<td class="num">{v}</td>')
            else:
                cells.append(f"<td>{html.escape(str(v))}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")

    return (
        f"<html><head><meta charset='utf-8'><style>{_CSS}</style></head><body>"
        f"<h3>{html.escape(title)} ({len(rows)} rows)</h3>"
        f"<div class='wrap'><table><thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div></body></html>"
    )


def save_html(rows: list, path="reports/db_result.html", title="DB Results", open_browser=True):
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_html(rows, title), encoding="utf-8")
    print(f"Saved: {out.resolve()}")
    if open_browser:
        webbrowser.open(out.resolve().as_uri())
    return out

def _default(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    return str(obj)


def to_json(data) -> str:
    return json.dumps(data, indent=2, default=_default, ensure_ascii=False)


def print_json(data):
    console.print(Syntax(to_json(data), "json", theme="monokai", word_wrap=True))


def print_row(row: dict, title="DB Result"):
    table = Table(title=title, show_lines=True)
    table.add_column("Column", style="cyan", no_wrap=True)
    table.add_column("Value", style="green", overflow="fold")
    for key, value in row.items():
        table.add_row(str(key), "NULL" if value is None else str(value))
    console.print(table)


def print_rows(rows: list, title="DB Results"):
    if not rows:
        console.print("[yellow]No rows returned[/yellow]")
        return
    table = Table(title=f"{title} ({len(rows)} rows)", show_lines=True)
    for col in rows[0].keys():
        table.add_column(str(col), overflow="fold")
    for row in rows:
        table.add_row(*["NULL" if v is None else str(v) for v in row.values()])
    console.print(table)