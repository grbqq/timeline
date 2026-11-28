"""timeline testleri."""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from timeline.parse import (
    LEVEL_RANK,
    Event,
    Timeline,
    build,
    parse_line,
    parse_timestamp,
)


# ---- zaman damgası ayrıştırma ---------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("2026-11-29 10:00:01", datetime(2026, 11, 29, 10, 0, 1)),
    ("2026-11-29T10:00:01", datetime(2026, 11, 29, 10, 0, 1)),
    ("2026-11-29T10:00:01Z", datetime(2026, 11, 29, 10, 0, 1)),
    ("2026-11-29T10:00:01.123Z", datetime(2026, 11, 29, 10, 0, 1, 123000)),
    ("2026-11-29 10:00:01.500", datetime(2026, 11, 29, 10, 0, 1, 500000)),
    ("29/11/2026 10:00:01", datetime(2026, 11, 29, 10, 0, 1)),
])
def test_parse_timestamp_formats(text, expected):
    got = parse_timestamp(text)
    assert got is not None
    assert got.replace(microsecond=got.microsecond // 1000 * 1000) == \
        expected.replace(microsecond=expected.microsecond // 1000 * 1000)


def test_parse_timestamp_with_offset():
    # +03:00 -> UTC'ye çevrilir (07:00)
    got = parse_timestamp("2026-11-29T10:00:01+03:00")
    assert got == datetime(2026, 11, 29, 7, 0, 1)


def test_parse_timestamp_syslog_with_year():
    got = parse_timestamp("Nov 29 10:00:01", default_year=2025)
    assert got is not None
    assert got.month == 11 and got.day == 29
    assert got.hour == 10


def test_parse_timestamp_epoch():
    got = parse_timestamp("1700000000")
    assert got is not None and got.year >= 2023


def test_parse_timestamp_none():
    assert parse_timestamp("zaman yok burada") is None
    assert parse_timestamp("") is None


# ---- satır çözümleme -----------------------------------------------------
def test_parse_line_basic():
    ev = parse_line("2026-11-29 10:00:01 INFO login ok", source="a.log", lineno=5)
    assert ev is not None
    assert ev.level == "info"
    assert ev.source == "a.log" and ev.line == 5
    assert "login ok" in ev.message


def test_parse_line_levels():
    for word, lvl in [("DEBUG", "debug"), ("WARN", "warn"), ("ERROR", "error"),
                      ("FATAL", "critical"), ("CRITICAL", "critical"),
                      ("TRACE", "trace")]:
        ev = parse_line(f"2026-11-29 10:00:01 {word} x")
        assert ev.level == lvl, word


def test_parse_line_warning_maps_to_warn():
    assert parse_line("2026-11-29 10:00:01 WARNING x").level == "warn"


def test_parse_line_no_timestamp_returns_none():
    assert parse_line("sadece metin") is None


def test_parse_line_empty_returns_none():
    assert parse_line("") is None
    assert parse_line("   \n") is None


def test_parse_line_strips_timestamp_from_message():
    ev = parse_line("2026-11-29 10:00:01 INFO hello world")
    assert "2026-11-29" not in ev.message
    assert "hello world" in ev.message


def test_event_to_dict():
    ev = parse_line("2026-11-29 10:00:01 INFO x")
    d = ev.to_dict()
    assert set(d) == {"ts", "level", "source", "line", "message"}
    assert d["ts"].startswith("2026-11-29T10:00:01")


def test_level_rank():
    assert LEVEL_RANK["critical"] > LEVEL_RANK["error"] > LEVEL_RANK["warn"]
    assert LEVEL_RANK["info"] > LEVEL_RANK["debug"]


# ---- timeline kurma ------------------------------------------------------
def test_build_single_file(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:03 INFO three\n"
                 "2026-11-29 10:00:01 INFO one\n"
                 "2026-11-29 10:00:02 INFO two\n")
    tl = build([str(f)])
    assert len(tl.events) == 3
    # kronolojik sıralı olmalı
    assert [e.message for e in tl.events] == ["one", "two", "three"]


def test_build_directory(tmp_path):
    (tmp_path / "a.log").write_text("2026-11-29 10:00:01 INFO a\n")
    (tmp_path / "b.log").write_text("2026-11-29 10:00:02 INFO b\n")
    tl = build([str(tmp_path)])
    assert len(tl.events) == 2
    assert len(tl.files) == 2


def test_build_merges_sources_chronologically(tmp_path):
    (tmp_path / "a.log").write_text("2026-11-29 10:00:05 INFO from_a\n")
    (tmp_path / "b.log").write_text("2026-11-29 10:00:01 INFO from_b\n")
    tl = build([str(tmp_path)])
    assert tl.events[0].message == "from_b"
    assert tl.events[1].message == "from_a"


def test_build_skips_unparseable_lines(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 INFO ok\n"
                 "bu satırda zaman yok\n"
                 "\n")
    tl = build([str(f)])
    assert len(tl.events) == 1
    assert tl.skipped_lines == 2


def test_build_missing_path():
    tl = build(["/tmp/yok-dizin-12345"])
    assert tl.errors
    assert tl.events == []


def test_timeline_duration(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:00 INFO s\n2026-11-29 10:05:30 INFO e\n")
    tl = build([str(f)])
    assert tl.duration == timedelta(minutes=5, seconds=30)


def test_timeline_summary(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:00 INFO a\n"
                 "2026-11-29 10:00:01 ERROR b\n"
                 "2026-11-29 10:00:02 ERROR c\n")
    tl = build([str(f)])
    s = tl.summary
    assert s["events"] == 3
    assert s["by_level"]["error"] == 2
    assert s["by_level"]["info"] == 1
    assert s["duration_seconds"] == 2


def test_empty_timeline_summary():
    s = Timeline().summary
    assert s["events"] == 0
    assert s["start"] is None


# ---- gerçekçi çoklu format ----------------------------------------------
def test_mixed_formats(tmp_path):
    (tmp_path / "syslog.log").write_text(
        "Nov 29 10:00:02 web01 sshd: Failed password\n")
    (tmp_path / "app.log").write_text(
        "2026-11-29T10:00:01.500Z INFO boot\n")
    (tmp_path / "fw.log").write_text(
        "2026-11-29 10:00:03 firewall BLOCK\n")
    tl = build([str(tmp_path)], default_year=2026)
    assert len(tl.events) == 3
    msgs = [e.message.split()[-1] for e in tl.events]
    assert tl.events[0].message.endswith("boot")
    assert tl.events[-1].message.endswith("BLOCK")


# ---- CLI -----------------------------------------------------------------
def test_cli_console(tmp_path, capsys):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 INFO hello\n")
    from timeline.cli import main
    assert main(["build", str(f), "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "hello" in out
    assert "1 / 1" in out


def test_cli_json(tmp_path, capsys):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 INFO x\n")
    from timeline.cli import main
    assert main(["build", str(f), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["events"] == 1
    assert data["events"][0]["message"] == "x"


def test_cli_markdown_out(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 ERROR boom\n")
    out = tmp_path / "r.md"
    from timeline.cli import main
    assert main(["build", str(f), "--format", "markdown", "--out", str(out)]) == 0
    text = out.read_text()
    assert "# Olay zaman çizelgesi" in text
    assert "boom" in text


def test_cli_html_out(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 ERROR boom\n")
    out = tmp_path / "r.html"
    from timeline.cli import main
    assert main(["build", str(f), "--format", "html", "--out", str(out)]) == 0
    assert "boom" in out.read_text()


def test_cli_min_level_filter(tmp_path, capsys):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 INFO a\n"
                 "2026-11-29 10:00:02 ERROR b\n")
    from timeline.cli import main
    assert main(["build", str(f), "--min-level", "warn", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["events"]) == 1
    assert data["events"][0]["level"] == "error"


def test_cli_grep_filter(tmp_path, capsys):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 INFO aaa\n"
                 "2026-11-29 10:00:02 INFO bbb\n")
    from timeline.cli import main
    assert main(["build", str(f), "--grep", "bbb", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["events"]) == 1


def test_cli_since_filter(tmp_path, capsys):
    f = tmp_path / "a.log"
    f.write_text("2026-11-29 10:00:01 INFO eski\n"
                 "2026-11-29 12:00:01 INFO yeni\n")
    from timeline.cli import main
    assert main(["build", str(f), "--since", "2026-11-29 11:00", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["events"]) == 1
    assert "yeni" in data["events"][0]["message"]


def test_cli_source_filter(tmp_path, capsys):
    (tmp_path / "auth.log").write_text("2026-11-29 10:00:01 INFO a\n")
    (tmp_path / "app.log").write_text("2026-11-29 10:00:02 INFO b\n")
    from timeline.cli import main
    assert main(["build", str(tmp_path), "--source", "auth", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["events"]) == 1


def test_cli_formats(capsys):
    from timeline.cli import main
    assert main(["formats"]) == 0
    assert "iso" in capsys.readouterr().out
