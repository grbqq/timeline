"""timeline komut satırı ve çıktı biçimleri.

    timeline logs/                          # markdown zaman çizelgesi
    timeline app.log auth.log --format html --out rapor.html
    timeline logs/ --min-level warn
    timeline logs/ --since "2026-11-29 10:00"
    timeline logs/ --json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .parse import LEVEL_RANK, Event, Timeline, build, parse_timestamp

LEVEL_ICON = {"trace": "·", "debug": "·", "info": "i",
              "warn": "!", "error": "x", "critical": "X"}
COLORS = {"trace": "\033[90m", "debug": "\033[90m", "info": "\033[0m",
          "warn": "\033[93m", "error": "\033[91m", "critical": "\033[95m"}
RESET = "\033[0m"


def filter_events(tl: Timeline, *, min_level: Optional[str] = None,
                  since: Optional[datetime] = None,
                  until: Optional[datetime] = None,
                  source_contains: Optional[str] = None,
                  grep: Optional[str] = None) -> List[Event]:
    out = []
    floor = LEVEL_RANK.get((min_level or "trace").lower(), 0)
    for e in tl.events:
        if e.level_rank < floor:
            continue
        if since and e.ts < since:
            continue
        if until and e.ts > until:
            continue
        if source_contains and source_contains not in e.source:
            continue
        if grep and grep.lower() not in e.raw.lower():
            continue
        out.append(e)
    return out


def render_markdown(events: List[Event], tl: Timeline) -> str:
    lines: List[str] = []
    s = tl.summary
    lines.append("# Olay zaman çizelgesi")
    lines.append("")
    if tl.start and tl.end:
        lines.append(f"- başlangıç: `{tl.start.isoformat(timespec='seconds')}`")
        lines.append(f"- bitiş     : `{tl.end.isoformat(timespec='seconds')}`")
        dur = tl.duration
        if dur:
            lines.append(f"- süre      : {_fmt_duration(dur)}")
    lines.append(f"- olay      : {len(events)}")
    lines.append(f"- kaynak    : {len(tl.files)} dosya")
    if s["by_level"]:
        parts = [f"{k}: {v}" for k, v in sorted(
            s["by_level"].items(), key=lambda x: LEVEL_RANK.get(x[0], 0))]
        lines.append(f"- seviye    : {', '.join(parts)}")
    lines.append("")
    lines.append("| zaman (UTC) | seviye | kaynak | olay |")
    lines.append("|---|---|---|---|")
    for e in events:
        src = Path(e.source).name if e.source else "-"
        msg = e.message.replace("|", "\\|")[:160]
        lines.append(f"| {e.ts.strftime('%Y-%m-%d %H:%M:%S')} | "
                     f"{e.level} | {src}:{e.line} | {msg} |")
    lines.append("")
    return "\n".join(lines)


def render_console(events: List[Event], tl: Timeline, *, color: bool = True) -> str:
    lines: List[str] = []
    s = tl.summary
    if tl.start and tl.end:
        lines.append(f"aralık: {tl.start.isoformat(timespec='seconds')} → "
                     f"{tl.end.isoformat(timespec='seconds')} "
                     f"({_fmt_duration(tl.duration) if tl.duration else '-'})")
    lines.append(f"olay  : {len(events)} / {s['events']} · dosya: {s['files']}")
    lines.append("")
    prev_ts: Optional[datetime] = None
    for e in events:
        col = COLORS.get(e.level, "") if color else ""
        rst = RESET if color else ""
        delta = ""
        if prev_ts is not None:
            d = (e.ts - prev_ts).total_seconds()
            if d >= 1:
                delta = f" (+{int(d)}s)"
        prev_ts = e.ts
        src = Path(e.source).name if e.source else "-"
        icon = LEVEL_ICON.get(e.level, "i")
        lines.append(f"{col}[{icon}]{rst} {e.ts.strftime('%H:%M:%S')}{delta:<8} "
                     f"{src:<16} {e.message[:110]}")
    return "\n".join(lines)


def render_html(events: List[Event], tl: Timeline,
                title: str = "Olay zaman çizelgesi") -> str:
    rows = []
    for e in events:
        src = Path(e.source).name if e.source else "-"
        rows.append(
            f"<tr class='{e.level}'><td class='mono'>{e.ts.strftime('%Y-%m-%d %H:%M:%S')}</td>"
            f"<td>{e.level}</td>"
            f"<td class='mono small'>{_esc(src)}:{e.line}</td>"
            f"<td>{_esc(e.message[:300])}</td></tr>")
    s = tl.summary
    by_level = "".join(
        f"<div class='card'><div class='k'>{k}</div><div class='v'>{v}</div></div>"
        for k, v in sorted(s["by_level"].items(), key=lambda x: LEVEL_RANK.get(x[0], 0)))
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>{_esc(title)}</title>
<style>
body{{font:14px/1.55 ui-sans-serif,system-ui,-apple-system,sans-serif;background:#0b0f16;color:#d5dee8;margin:0;padding:28px}}
h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#6b7d92;margin-bottom:18px;font-size:13px}}
.cards{{display:flex;gap:12px;margin-bottom:18px;flex-wrap:wrap}}
.card{{background:#131b26;border:1px solid #20303f;border-radius:10px;padding:10px 16px;min-width:80px}}
.card .k{{color:#6b7d92;font-size:11px;text-transform:uppercase}}
.card .v{{font-size:20px;font-weight:700;color:#fff}}
table{{width:100%;border-collapse:collapse;background:#131b26;border-radius:10px;overflow:hidden;font-size:13px}}
th{{text-align:left;padding:9px 10px;background:#0f1721;color:#6b7d92;font-size:11px;text-transform:uppercase}}
td{{padding:7px 10px;border-top:1px solid #1b2735;vertical-align:top}}
tr.warn td:first-child{{border-left:3px solid #ffb03a}}
tr.error td:first-child{{border-left:3px solid #ff5c5c}}
tr.critical td:first-child{{border-left:3px solid #ff2d78}}
tr.debug td,tr.trace td{{color:#8fa2b5}}
.mono{{font-family:ui-monospace,Menlo,monospace}} .small{{color:#8fa2b5;font-size:12px}}
</style></head><body>
<h1>{_esc(title)}</h1>
<div class="sub">{s['start']} → {s['end']} · {s['files']} dosya · {len(events)} olay</div>
<div class="cards">{by_level}</div>
<table><thead><tr><th>zaman (UTC)</th><th>seviye</th><th>kaynak</th><th>olay</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
</body></html>"""


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _fmt_duration(d) -> str:
    secs = int(d.total_seconds()) if d else 0
    if secs < 60:
        return f"{secs} sn"
    if secs < 3600:
        return f"{secs // 60} dk {secs % 60} sn"
    if secs < 86400:
        return f"{secs // 3600} sa {secs % 3600 // 60} dk"
    return f"{secs // 86400} gün {secs % 86400 // 3600} sa"


def cmd_build(args) -> int:
    tl = build(args.paths, default_year=args.year)

    since = None
    until = None
    if args.since:
        since = parse_timestamp(args.since) or _parse_isodate(args.since)
    if args.until:
        until = parse_timestamp(args.until) or _parse_isodate(args.until)

    events = filter_events(tl, min_level=args.min_level, since=since,
                           until=until, source_contains=args.source,
                           grep=args.grep)

    if args.json:
        print(json.dumps({"summary": tl.summary,
                          "events": [e.to_dict() for e in events]},
                         ensure_ascii=False, indent=1))
        return 0

    if args.format == "html":
        Path(args.out).write_text(render_html(events, tl, args.title),
                                  encoding="utf-8")
        print(f"HTML yazıldı: {args.out}", file=sys.stderr)
        return 0

    if args.format == "markdown":
        text = render_markdown(events, tl)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"Markdown yazıldı: {args.out}", file=sys.stderr)
        else:
            print(text)
        return 0

    on = sys.stdout.isatty() and not args.no_color
    print(render_console(events, tl, color=on))
    if tl.errors:
        print(f"\nuyarı: {len(tl.errors)} hata", file=sys.stderr)
    return 0


def _parse_isodate(text: str) -> Optional[datetime]:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def cmd_formats(args) -> int:
    from .parse import TS_FORMATS
    print("desteklenen zaman damgası biçimleri:")
    for name, pat, _fmt, _tz in TS_FORMATS:
        print(f"  {name:<10} {pat.pattern[:60]}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="timeline",
                                description="loglardan olay zaman çizelgesi")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="zaman çizelgesi kur")
    b.add_argument("paths", nargs="+", help="log dosyaları/dizinleri")
    b.add_argument("--format", choices=("console", "markdown", "html"),
                   default="console")
    b.add_argument("--out", help="çıktı dosyası")
    b.add_argument("--title", default="Olay zaman çizelgesi")
    b.add_argument("--json", action="store_true")
    b.add_argument("--min-level", choices=tuple(LEVEL_RANK),
                   help="bu seviyenin altını gösterme")
    b.add_argument("--since", help="başlangıç: '2026-11-29 10:00'")
    b.add_argument("--until", help="bitiş")
    b.add_argument("--source", help="yalnızca yolu bu metni içeren dosyalar")
    b.add_argument("--grep", help="yalnızca bu metni içeren satırlar")
    b.add_argument("--year", type=int, help="syslog satırları için yıl (varsayılan: bu yıl)")
    b.add_argument("--no-color", action="store_true")
    b.set_defaults(func=cmd_build)

    f = sub.add_parser("formats", help="zaman biçimlerini listele")
    f.set_defaults(func=cmd_formats)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
