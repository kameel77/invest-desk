"""Light and dark theme: both are complete, readable, and applied before the first paint."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app import auth

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"
CSS = (STATIC / "styles.css").read_text(encoding="utf-8")


def tokens(selector: str) -> dict[str, str]:
    block = re.search(rf"^{re.escape(selector)} \{{(.*?)^\}}", CSS, re.S | re.M)
    assert block, selector
    return dict(re.findall(r"(--[\w-]+): ([^;]+);", block[1]))


THEMES = {"dark": tokens(":root"), "light": tokens(':root[data-theme="light"]')}


def rgb(colour: str) -> list[float]:
    return [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def contrast(a: list[float], b: list[float]) -> float:
    def luminance(c: list[float]) -> float:
        r, g, b_ = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)
        return .2126 * r + .7152 * g + .0722 * b_
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_both_themes_define_the_same_colours():
    assert THEMES["dark"].keys() == THEMES["light"].keys()


def test_no_colour_is_fixed_outside_the_themes():
    rules = re.sub(r"^:root.*?^\}", "", CSS, flags=re.S | re.M)
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b(?=[;\s,)])|rgba?\([^)]*\)", rules) == []
    for script in STATIC.glob("*.js"):
        assert re.findall(r'"#[0-9a-fA-F]{6}"', script.read_text(encoding="utf-8")) == [], script.name


@pytest.mark.parametrize("theme", THEMES)
def test_text_is_readable(theme):
    t = {k: rgb(v) for k, v in THEMES[theme].items() if v.startswith("#")}
    pairs = [(text, on) for text in ("--fg", "--muted") for on in ("--bg", "--side", "--card", "--raised")]
    pairs += [("--green", "--card"), ("--red", "--card"), ("--placeholder", "--bg"),
              ("--on-accent", "--accent"), ("--on-red", "--red"), ("--bg", "--fg")]
    low = {p: round(contrast(t[p[0]], t[p[1]]), 2) for p in pairs if contrast(t[p[0]], t[p[1]]) < 4.5}
    for name in ("--green", "--red"):          # a badge: its colour on a 16% tint of itself
        tint = [.16 * c + .84 * k for c, k in zip(t[name], t["--card"])]
        if contrast(t[name], tint) < 4.5:
            low[(name, "badge")] = round(contrast(t[name], tint), 2)
    assert low == {}
    lines = [t[f"--line-{i}"] for i in range(1, 5)]          # averages on the price chart
    assert all(contrast(line, t["--card"]) >= 3 for line in lines)


def test_saved_theme_is_applied_before_the_stylesheet_on_every_page():
    dashboard = (STATIC / "index.html").read_text(encoding="utf-8")
    login = auth._login_page(True).body.decode()
    script = re.search(r"<script>.*tdTheme.*</script>", dashboard)
    assert script and script[0] in login
    for page in (dashboard, login):
        assert page.index("tdTheme") < page.index('rel="stylesheet"')
