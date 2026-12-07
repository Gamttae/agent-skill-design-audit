"""Tests for design-audit: contrast math, each rule, CLI behaviour."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from design_audit import check_page, contrast_ratio, parse_color  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

CLEAN_PAGE = """<!DOCTYPE html>
<html>
<head><style>
body { font-family: Inter, sans-serif; color: #111111; background-color: #ffffff; font-size: 16px; }
h1 { font-size: 32px; }
p { font-size: 16px; }
</style></head>
<body>
<h1>Welcome</h1>
<p>Hello, world.</p>
<img src="hero.png" alt="A hero image">
</body>
</html>
"""


def ids(findings):
    return sorted(f["id"] for f in findings)


def test_contrast_black_on_white_is_21():
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0, rel=0.01)


def test_contrast_same_color_is_1():
    assert contrast_ratio((120, 120, 120), (120, 120, 120)) == pytest.approx(1.0)


def test_contrast_gray_777_on_white_below_4_5():
    ratio = contrast_ratio(parse_color("#777777"), parse_color("#ffffff"))
    assert ratio == pytest.approx(4.48, rel=0.02)
    assert ratio < 4.5


def test_parse_color_hex_3_digit():
    assert parse_color("#fff") == (255, 255, 255)
    assert parse_color("#000") == (0, 0, 0)


def test_parse_color_hex_6_digit_and_rgb():
    assert parse_color("#7c3aed") == (124, 58, 237)
    assert parse_color("rgb(10, 20, 30)") == (10, 20, 30)


def test_parse_color_named_and_invalid():
    assert parse_color("black") == (0, 0, 0)
    assert parse_color("not-a-color") is None
    assert parse_color("rgba(0, 0, 0, 0.5)") is None
    assert parse_color("currentColor") is None


def test_clean_page_has_no_findings():
    assert check_page(CLEAN_PAGE, []) == []


def test_da001_inline_low_contrast_is_error():
    page = "<html><body><h1>T</h1><p style=\"color: #777777;\">Dim text.</p></body></html>"
    findings = check_page(page, [])
    da001 = [f for f in findings if f["id"] == "DA001"]
    assert len(da001) == 1
    assert da001[0]["severity"] == "error"
    assert "4.48" in da001[0]["message"]


def test_da001_css_rule_class_resolves():
    page = (
        "<html><head><style>.muted { color: #777777; }</style></head>"
        "<body><h1>T</h1><p class=\"muted\">Dim text.</p></body></html>"
    )
    assert "DA001" in ids(check_page(page, []))


def test_da001_inherits_body_color():
    page = (
        "<html><head><style>body { color: #777777; }</style></head>"
        "<body><h1>T</h1><p>Dim text.</p></body></html>"
    )
    assert "DA001" in ids(check_page(page, []))


def test_da001_skips_unresolvable_color():
    page = "<html><body><h1>T</h1><p style=\"color: rgba(0, 0, 0, 0.5);\">Faded.</p></body></html>"
    assert "DA001" not in ids(check_page(page, []))


def test_da002_no_font_family():
    page = "<html><body><h1>T</h1><p>Text.</p></body></html>"
    assert "DA002" in ids(check_page(page, []))


def test_da002_default_stack_only():
    page = (
        "<html><head><style>body { font-family: sans-serif; }</style></head>"
        "<body><h1>T</h1><p>Text.</p></body></html>"
    )
    assert "DA002" in ids(check_page(page, []))


def test_da002_named_font_is_clean():
    page = (
        "<html><head><style>body { font-family: Inter, sans-serif; }</style></head>"
        "<body><h1>T</h1><p>Text.</p></body></html>"
    )
    assert "DA002" not in ids(check_page(page, []))


def test_da003_purple_blue_gradient():
    page = (
        "<html><head><style>.hero { background: linear-gradient(90deg, #7c3aed, #3b82f6); }</style></head>"
        "<body><h1>T</h1></body></html>"
    )
    assert "DA003" in ids(check_page(page, []))


def test_da003_literal_purple_blue_words():
    page = (
        "<html><head><style>.hero { background: linear-gradient(purple, blue); }</style></head>"
        "<body><h1>T</h1></body></html>"
    )
    assert "DA003" in ids(check_page(page, []))


def test_da003_other_gradient_is_clean():
    page = (
        "<html><head><style>.hero { background: linear-gradient(#ff0000, #00ff00); }</style></head>"
        "<body><h1>T</h1></body></html>"
    )
    assert "DA003" not in ids(check_page(page, []))


def test_da004_four_px_sizes():
    page = (
        "<html><head><style>"
        "p { font-size: 12px; } h2 { font-size: 14px; } h1 { font-size: 20px; } small { font-size: 10px; }"
        "</style></head><body><h1>T</h1><p>Text.</p></body></html>"
    )
    assert "DA004" in ids(check_page(page, []))


def test_da004_three_px_sizes_is_clean():
    page = (
        "<html><head><style>"
        "p { font-size: 14px; } h1 { font-size: 20px; } small { font-size: 12px; }"
        "</style></head><body><h1>T</h1><p>Text.</p></body></html>"
    )
    assert "DA004" not in ids(check_page(page, []))


def test_da005_img_without_alt():
    page = "<html><body><h1>T</h1><img src=\"a.png\"></body></html>"
    findings = check_page(page, [])
    assert len([f for f in findings if f["id"] == "DA005"]) == 1


def test_da005_img_with_alt_is_clean():
    page = "<html><body><h1>T</h1><img src=\"a.png\" alt=\"A picture\"></body></html>"
    assert "DA005" not in ids(check_page(page, []))


def test_da005_empty_alt_counts_as_present():
    page = "<html><body><h1>T</h1><img src=\"a.png\" alt=\"\"></body></html>"
    assert "DA005" not in ids(check_page(page, []))


def test_da006_no_h1():
    page = "<html><body><p>Text.</p></body></html>"
    assert "DA006" in ids(check_page(page, []))


def test_da006_two_h1():
    page = "<html><body><h1>One</h1><h1>Two</h1></body></html>"
    assert "DA006" in ids(check_page(page, []))


def test_da006_one_h1_is_clean():
    page = "<html><body><h1>Only</h1></body></html>"
    assert "DA006" not in ids(check_page(page, []))


def test_external_css_file_is_used(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("<html><body><h1>T</h1><p class=\"muted\">Dim.</p></body></html>")
    css = tmp_path / "style.css"
    css.write_text(".muted { color: #777777; }\n")
    findings = check_page(page.read_text(), [(css.read_text(), 1)])
    assert "DA001" in ids(findings)


def test_cli_clean_page_exits_zero(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(CLEAN_PAGE)
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "design_audit.py"), str(page)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Page is clean." in result.stdout


def test_cli_findings_exit_two(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("<html><body><p>Text.</p></body></html>")
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "design_audit.py"), str(page)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "DA006" in result.stdout


def test_cli_json_output(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("<html><body><p>Text.</p></body></html>")
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "design_audit.py"), str(page), "--format", "json"],
        capture_output=True,
        text=True,
    )
    data = json.loads(result.stdout)
    assert any(f["id"] == "DA006" for f in data)


def test_cli_missing_file_exits_one(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "design_audit.py"), str(tmp_path / "nope.html")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1


def test_cli_missing_css_exits_one(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(CLEAN_PAGE)
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "design_audit.py"), str(page), "--css", str(tmp_path / "nope.css")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
