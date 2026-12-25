"""Every label on the dashboard has an explanation. A new field without one would leave the owner guessing."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
SCRIPTS = ("app.js", "charttools.js", "fundamentals.js", "analytics.js", "backtest.js", "holdings.js", "strategy.js")
# Company facts that explain themselves.
PLAIN = {"Nazwa", "Sektor", "Branża", "Kraj", "Pracownicy"}


def explained() -> dict[str, list[str]]:
    source = (STATIC / "help.js").read_text(encoding="utf-8")
    return {key.split("@")[0]: re.findall(r'"((?:[^"\\]|\\.)*)"', rest)
            for key, rest in re.findall(r'^    "([^"]+)": \[(.*)\],$', source, re.M)}


def shown() -> set[str]:
    js = "\n".join((STATIC / f).read_text(encoding="utf-8") for f in SCRIPTS)
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    page = re.sub(r'<div class="view" id="view-guide">.*?(?=<div class="view")', "", page, flags=re.S)
    found = set(re.findall(r'label: "([^"]+)"', js))
    found |= set(re.findall(r'\b(?:stat|sStat|statBox|compRow|fundBox)\("([^"]+)"', js))
    found |= set(re.findall(r'^\s+\["([^"]+)", (?!")', js, re.M))
    found |= set(re.findall(r'<div class="row"><span>([^<$]+)</span>', js)) | set(re.findall(r"<h3>([^<$]+)</h3>", js))
    found |= {t.strip() for t in re.findall(r'<(?:h2|h3 class="mini-h[^"]*"|label|span class="tool-name")>([^<]+)', page)}
    found |= set(re.findall(r'rule\("([^"]+)"', (ROOT / "app" / "gpw_strategy.py").read_text(encoding="utf-8")))
    return found


def test_every_label_is_explained():
    labels = shown()
    assert len(labels) > 120                       # the patterns above still match the scripts
    assert sorted(labels - set(explained()) - PLAIN) == []


def test_each_explanation_says_what_it_is_and_what_to_do():
    for label, texts in explained().items():
        assert len(texts) == 2 and all(t.endswith((".", "?")) for t in texts), label


def test_ids_and_tabs_match_the_page():
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "check_dashboard.py")], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout


@pytest.mark.parametrize("on_server, expected", [(True, "Serwer pobiera"), (False, "install_service.sh")])
def test_missing_quotes_message_fits_where_the_app_runs(monkeypatch, on_server, expected):
    from app import config, gpw_strategy
    monkeypatch.setattr(config, "DAILY", on_server)
    assert expected in gpw_strategy.report()["notes"][0]


def test_start_waits_for_the_scripts_of_every_screen():
    # Reloading on "Strategia GPW" used to leave the page empty: its script comes after app.js.
    start = (STATIC / "app.js").read_text(encoding="utf-8").split('document.addEventListener("DOMContentLoaded"')
    assert len(start) == 2 and "await loadAccount()" in start[1] and "await loadAccount()" not in start[0]
