"""Zaman damgası ayrıştırma ve satır çözümleme."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# zaman damgası biçimleri
# ---------------------------------------------------------------------------
# (isim, regex, strptime biçimi, tz bilgisi var mı)
TS_FORMATS: List[Tuple[str, "re.Pattern[str]", str, bool]] = [
    # 2026-11-29T10:00:01.123456Z
    ("iso_ms_z", re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}\.\d{1,9}Z)"),
     "%Y-%m-%dT%H:%M:%S.%fZ", True),
    # 2026-11-29T10:00:01Z
    ("iso_z", re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}Z)"),
     "%Y-%m-%dT%H:%M:%SZ", True),
    # 2026-11-29T10:00:01.123+03:00  /  +0300
    ("iso_off", re.compile(
        r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?"
        r"(?:[+-]\d{2}:?\d{2}))"), None, True),
    # 2026-11-29 10:00:01.123
    ("iso_ms", re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}\.\d{1,9})"),
     "%Y-%m-%d %H:%M:%S.%f", False),
    # 2026-11-29 10:00:01
    ("iso", re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})"),
     "%Y-%m-%d %H:%M:%S", False),
    # 29/11/2026 10:00:01  (gün/ay/yıl)
    ("dmy", re.compile(r"(\d{1,2}[/.]\d{1,2}[/.]\d{4}[ ]\d{2}:\d{2}:\d{2})"),
     "%d/%m/%Y %H:%M:%S", False),
    # 11/29/2026 10:00:01 (ay/gün/yıl — ABD)
    ("mdy", re.compile(r"(\d{1,2}/\d{1,2}/\d{4}[ ]\d{2}:\d{2}:\d{2})"),
     "%m/%d/%Y %H:%M:%S", False),
    # Nov 29 10:00:01 (syslog, yıl yok)
    ("syslog", re.compile(r"([A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})"),
     "%b %d %H:%M:%S", False),
    # 1700000000.123 (epoch)
    ("epoch", re.compile(r"\b(1[5-9]\d{8}(?:\.\d{1,6})?)\b"), None, True),
]

LEVEL_RE = re.compile(
    r"\b(TRACE|DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|ERR|CRIT|CRITICAL|"
    r"ALERT|EMERG|FATAL|SEVERE)\b", re.I)

LEVEL_NORMALIZE = {
    "trace": "trace", "debug": "debug", "info": "info", "notice": "info",
    "warn": "warn", "warning": "warn", "error": "error", "err": "error",
    "crit": "critical", "critical": "critical", "alert": "critical",
    "emerg": "critical", "fatal": "critical", "severe": "critical",
}

LEVEL_RANK = {"trace": 0, "debug": 1, "info": 2, "warn": 3,
              "error": 4, "critical": 5}


def _try(dt_text: str, fmt: Optional[str]) -> Optional[datetime]:
    if fmt is None:
        return None
    for candidate in (fmt,):
        try:
            return datetime.strptime(dt_text.replace("T", " "), candidate)
        except ValueError:
            try:
                return datetime.strptime(dt_text, candidate)
            except ValueError:
                continue
    return None


def parse_timestamp(text: str, default_year: Optional[int] = None) -> Optional[datetime]:
    """Metinden zaman damgası çıkarır (naive: UTC kabul edilir)."""
    for name, pat, fmt, has_tz in TS_FORMATS:
        m = pat.search(text)
        if not m:
            continue
        raw = m.group(1)

        if name == "epoch":
            try:
                return datetime.fromtimestamp(float(raw), tz=timezone.utc).replace(tzinfo=None)
            except (ValueError, OSError):
                continue

        if has_tz and ("+" in raw or "-" in raw[10:] or raw.endswith("Z")):
            iso = raw.replace(" ", "T")
            iso = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", iso)
            try:
                dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
                return dt.astimezone(timezone.utc).replace(tzinfo=None)
            except ValueError:
                pass

        if fmt:
            clean = raw.replace("T", " ")
            try:
                dt = datetime.strptime(clean, fmt)
                if name in ("iso_ms", "iso", "dmy", "mdy"):
                    # biçimde tz yok -> UTC kabul et
                    return dt
                if name == "syslog":
                    year = default_year or datetime.now(timezone.utc).year
                    dt = dt.replace(year=year)
                    # gelecekteki tarih -> bir önceki yıl
                    if dt > datetime.now() + timedelta(days=1):
                        dt = dt.replace(year=year - 1)
                    return dt
                return dt
            except ValueError:
                # milisaniye biçimleri için esnek deneme
                base = clean.split(".")[0]
                try:
                    return datetime.strptime(base, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
    return None


# ---------------------------------------------------------------------------
# satır çözümleme
# ---------------------------------------------------------------------------
@dataclass
class Event:
    """Zaman çizelgesindeki tek olay."""

    ts: datetime
    message: str
    source: str = ""
    line: int = 0
    level: str = "info"
    raw: str = ""

    @property
    def level_rank(self) -> int:
        return LEVEL_RANK.get(self.level, 2)

    def to_dict(self) -> dict:
        return {
            "ts": self.ts.isoformat(timespec="milliseconds"),
            "level": self.level,
            "source": self.source,
            "line": self.line,
            "message": self.message,
        }


def parse_line(line: str, source: str = "", lineno: int = 0,
               default_year: Optional[int] = None) -> Optional[Event]:
    """Tek satırı olay nesnesine çevirir; zaman damgası yoksa None."""
    stripped = line.rstrip("\n")
    if not stripped.strip():
        return None
    ts = parse_timestamp(stripped, default_year=default_year)
    if ts is None:
        return None

    # mesaj: zaman damgasını satırdan çıkar
    message = stripped
    for _name, pat, _fmt, _tz in TS_FORMATS:
        m = pat.search(message)
        if m:
            message = message[:m.start()] + message[m.end():]
            break
    message = message.strip(" \t-|:")

    level = "info"
    lm = LEVEL_RE.search(stripped)
    if lm:
        level = LEVEL_NORMALIZE.get(lm.group(1).lower(), "info")
        # seviye sözcüğünü mesajdan çıkar (ayrı alanda duruyor)
        if lm.group(0) in message:
            message = message.replace(lm.group(0), "", 1).strip(" \t-|:[]")

    return Event(ts=ts, message=message, source=source, line=lineno,
                 level=level, raw=stripped)


# ---------------------------------------------------------------------------
# çoklu kaynak
# ---------------------------------------------------------------------------
@dataclass
class Timeline:
    events: List[Event] = field(default_factory=list)
    files: List[str] = field(default_factory=list)
    skipped_lines: int = 0
    errors: List[str] = field(default_factory=list)

    def sort(self) -> None:
        self.events.sort(key=lambda e: (e.ts, e.source, e.line))

    @property
    def start(self) -> Optional[datetime]:
        return self.events[0].ts if self.events else None

    @property
    def end(self) -> Optional[datetime]:
        return self.events[-1].ts if self.events else None

    @property
    def duration(self) -> Optional[timedelta]:
        if not self.events:
            return None
        return self.end - self.start

    @property
    def summary(self) -> dict:
        by_level: Dict[str, int] = {}
        by_source: Dict[str, int] = {}
        for e in self.events:
            by_level[e.level] = by_level.get(e.level, 0) + 1
            by_source[e.source] = by_source.get(e.source, 0) + 1
        return {
            "events": len(self.events),
            "files": len(self.files),
            "start": self.start.isoformat(timespec="seconds") if self.start else None,
            "end": self.end.isoformat(timespec="seconds") if self.end else None,
            "duration_seconds": int(self.duration.total_seconds()) if self.duration else None,
            "by_level": by_level,
            "by_source": by_source,
            "skipped_lines": self.skipped_lines,
            "errors": len(self.errors),
        }


def build(paths: List[str], *, default_year: Optional[int] = None,
          max_events: int = 500_000) -> Timeline:
    """Verilen log dosyalarından zaman çizelgesi kurar."""
    from pathlib import Path

    tl = Timeline()
    for path in paths:
        p = Path(path)
        if not p.exists():
            tl.errors.append(f"yol yok: {path}")
            continue
        files = [p] if p.is_file() else sorted(
            [f for f in p.rglob("*") if f.is_file()])
        for f in files:
            tl.files.append(str(f))
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                tl.errors.append(f"{f}: {exc}")
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                ev = parse_line(line, source=str(f), lineno=lineno,
                                default_year=default_year)
                if ev is None:
                    tl.skipped_lines += 1
                    continue
                tl.events.append(ev)
                if len(tl.events) >= max_events:
                    tl.sort()
                    return tl
    tl.sort()
    return tl
