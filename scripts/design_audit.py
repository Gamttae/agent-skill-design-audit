"""Audit a single HTML page for the generic AI-made look and design hygiene.

Parses the HTML with `html.parser`, reads <style> blocks, an optional
linked CSS file, and inline styles, then checks six rules: text
contrast (DA001), default-only fonts (DA002), the purple-to-blue AI
gradient (DA003), too many font sizes (DA004), images without alt
text (DA005), and the <h1> count (DA006).

The CSS matcher is deliberately simple: tag, .class, #id, and simple
compound selectors; for descendant selectors only the last part is
matched. Elements whose colors cannot be resolved (rgba with alpha,
`currentColor`, `inherit`, unknown names) are skipped, not flagged.

Exit codes: 0 = clean, 2 = findings, 1 = usage error.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from html.parser import HTMLParser

HEX_RE = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
RGB_RE = re.compile(
    r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})"
    r"(?:\s*,\s*([\d.]+))?\s*\)"
)
RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")
FONT_FAMILY_RE = re.compile(r"font-family\s*:\s*([^;}\n]+)", re.IGNORECASE)
FONT_SIZE_RE = re.compile(r"font-size\s*:\s*([\d.]+)px", re.IGNORECASE)
GRADIENT_RE = re.compile(r"(?:linear|radial)-gradient\s*\(", re.IGNORECASE)

NAMED_COLORS = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "purple": (128, 0, 128),
    "violet": (238, 130, 238),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "silver": (192, 192, 192),
    "yellow": (255, 255, 0),
    "orange": (255, 165, 0),
    "pink": (255, 192, 203),
    "brown": (165, 42, 42),
    "navy": (0, 0, 128),
    "teal": (0, 128, 128),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "dodgerblue": (30, 144, 255),
    "deepskyblue": (0, 191, 255),
    "rebeccapurple": (102, 51, 153),
}

# Tokens that mean "no real typeface was chosen" -- generic families
# plus the fonts every OS ships. Anything else is a named font.
SYSTEM_FONT_TOKENS = {
    "serif", "sans-serif", "monospace", "cursive", "fantasy",
    "system-ui", "ui-sans-serif", "ui-serif", "ui-monospace",
    "-apple-system", "blinkmacsystemfont",
    "arial", "helvetica", "helvetica neue", "times new roman",
    "georgia", "verdana", "tahoma", "trebuchet ms", "courier new",
    "consolas", "segoe ui", "roboto", "noto sans", "noto serif",
    "lucida grande", "palatino", "garamond",
}

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


def parse_color(value: str) -> tuple[int, int, int] | None:
    """Parse a CSS color into (r, g, b); None when it cannot be resolved."""
    value = value.strip().lower()
    if not value or value in {"transparent", "currentcolor", "inherit", "initial", "unset", "none"}:
        return None
    match = HEX_RE.fullmatch(value)
    if match:
        hexpart = match.group(1)
        if len(hexpart) == 3:
            hexpart = "".join(ch * 2 for ch in hexpart)
        return (
            int(hexpart[0:2], 16),
            int(hexpart[2:4], 16),
            int(hexpart[4:6], 16),
        )
    match = RGB_RE.fullmatch(value)
    if match:
        alpha = match.group(4)
        if alpha is not None and float(alpha) < 1:
            return None
        return (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    return NAMED_COLORS.get(value)


def _linearize(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * _linearize(r) + 0.7152 * _linearize(g) + 0.0722 * _linearize(b)


def contrast_ratio(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    lighter = max(relative_luminance(first), relative_luminance(second))
    darker = min(relative_luminance(first), relative_luminance(second))
    return (lighter + 0.05) / (darker + 0.05)


def hue_of(rgb: tuple[int, int, int]) -> float:
    """Hue in degrees, 0-360, for the purple/blue gradient check."""
    r, g, b = (c / 255 for c in rgb)
    top, bottom = max(r, g, b), min(r, g, b)
    if top == bottom:
        return 0.0
    delta = top - bottom
    if top == r:
        hue = 60 * (((g - b) / delta) % 6)
    elif top == g:
        hue = 60 * ((b - r) / delta + 2)
    else:
        hue = 60 * ((r - g) / delta + 4)
    return hue % 360


def _is_purple(rgb: tuple[int, int, int]) -> bool:
    return 260 <= hue_of(rgb) <= 300


def _is_blue(rgb: tuple[int, int, int]) -> bool:
    return 200 <= hue_of(rgb) <= 255


def parse_declarations(text: str) -> dict[str, str]:
    declarations: dict[str, str] = {}
    for part in text.split(";"):
        if ":" in part:
            prop, value = part.split(":", 1)
            declarations[prop.strip().lower()] = value.strip()
    return declarations


def parse_css_rules(css: str, base_line: int) -> list[dict]:
    """Parse `selector { declarations }` rules, keeping their line."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    rules = []
    for match in RULE_RE.finditer(css):
        selectors = [s.strip() for s in match.group(1).split(",") if s.strip()]
        declarations = parse_declarations(match.group(2))
        if selectors and declarations:
            line = base_line + css[: match.start()].count("\n")
            rules.append({"selectors": selectors, "declarations": declarations, "line": line})
    return rules


def _simple_part(selector: str) -> str:
    """Last part of a descendant selector; the matcher only handles that."""
    return selector.strip().split()[-1]


def selector_matches(selector: str, element: "Element") -> bool:
    part = _simple_part(selector)
    if part == "*":
        return True
    tag_match = re.match(r"^([a-zA-Z][a-zA-Z0-9]*)", part)
    tag = tag_match.group(1).lower() if tag_match else None
    if tag and tag != element.tag:
        return False
    for class_name in re.findall(r"\.([a-zA-Z0-9_-]+)", part):
        if class_name not in element.classes:
            return False
    for id_name in re.findall(r"#([a-zA-Z0-9_-]+)", part):
        if id_name != element.id:
            return False
    return True


def specificity(selector: str) -> tuple[int, int, int]:
    ids = len(re.findall(r"#[a-zA-Z0-9_-]+", selector))
    classes = len(re.findall(r"\.[a-zA-Z0-9_-]+", selector))
    tags = len(re.findall(r"(?:^|[\s>+~])([a-zA-Z][a-zA-Z0-9]*)", selector))
    return (ids, classes, tags)


class Element:
    def __init__(self, tag: str, attrs: dict[str, str], line: int, parent: "Element | None"):
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.parent = parent
        self.children: list[Element] = []
        self.text = ""
        self.classes = attrs.get("class", "").split()
        self.id = attrs.get("id", "")

    def label(self) -> str:
        label = f"<{self.tag}"
        if self.id:
            label += f"#{self.id}"
        elif self.classes:
            label += "." + ".".join(self.classes)
        return label + ">"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("document", {}, 1, None)
        self.stack: list[Element] = [self.root]
        self.style_blocks: list[tuple[str, int]] = []
        self._in_style = False
        self._style_start = 1
        self._style_buffer: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        tag = tag.lower()
        line = self.getpos()[0]
        attrs_dict = {name: (value or "") for name, value in attrs}
        if tag == "style":
            self._in_style = True
            self._style_start = line
            self._style_buffer = []
            return
        if tag == "script":
            self._in_script = True
            return
        element = Element(tag, attrs_dict, line, self.stack[-1])
        self.stack[-1].children.append(element)
        if tag not in VOID_TAGS:
            self.stack.append(element)

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if tag == "style" and self._in_style:
            self.style_blocks.append(("".join(self._style_buffer), self._style_start))
            self._in_style = False
            return
        if tag == "script":
            self._in_script = False
            return
        if len(self.stack) > 1 and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_data(self, data: str):
        if self._in_style:
            self._style_buffer.append(data)
        elif not self._in_script:
            self.stack[-1].text += data


def iter_elements(element: Element) -> list[Element]:
    found = [element]
    for child in element.children:
        found.extend(iter_elements(child))
    return found


def matching_declarations(element: Element, rules: list[dict]) -> dict[str, str]:
    """Declarations that apply to an element, lowest to highest priority."""
    matched: list[tuple[tuple[int, int, int], int, dict[str, str]]] = []
    for order, rule in enumerate(rules):
        for selector in rule["selectors"]:
            if selector_matches(selector, element):
                matched.append((specificity(selector), order, rule["declarations"]))
    matched.sort(key=lambda item: (item[0], item[1]))
    merged: dict[str, str] = {}
    for _, _, declarations in matched:
        merged.update(declarations)
    return merged


def _first_color_in(value: str) -> tuple[int, int, int] | None:
    """First color embedded in a value, e.g. a background shorthand."""
    match = HEX_RE.search(value)
    if match:
        return parse_color(match.group(0))
    rgb_match = RGB_RE.search(value)
    if rgb_match:
        return parse_color(rgb_match.group(0))
    for word in re.findall(r"[a-zA-Z]+", value):
        if word.lower() in NAMED_COLORS:
            return NAMED_COLORS[word.lower()]
    return None


def _color_from(declarations: dict[str, str], prop: str) -> tuple[int, int, int] | None:
    if prop in declarations:
        color = parse_color(declarations[prop])
        if color is not None:
            return color
        if prop == "background-color":
            return _first_color_in(declarations[prop])
    if prop == "background-color" and "background" in declarations:
        return _first_color_in(declarations["background"])
    return None


def _effective_value(element: Element, rules: list[dict], prop: str) -> str | None:
    """First declared value for a property, walking up ancestors.

    Color inherits in CSS, so the walk is right for color; for
    background-color it finds the nearest painted backdrop, which is
    what the text actually sits on.
    """
    node: Element | None = element
    while node is not None and node.tag != "document":
        declarations = matching_declarations(node, rules)
        if "style" in node.attrs:
            declarations.update(parse_declarations(node.attrs["style"]))
        if prop in declarations:
            return declarations[prop]
        if prop == "background-color" and "background" in declarations:
            return declarations["background"]
        node = node.parent
    return None


def resolve_colors(element: Element, rules: list[dict]) -> tuple[tuple[int, int, int] | None, tuple[int, int, int] | None]:
    """(text color, background color) for an element.

    Not declared anywhere means the browser default (black on white).
    Declared but unparseable (semi-transparent rgba, currentColor,
    unknown names) means (None, None): the element is skipped, not
    guessed at.
    """
    color_value = _effective_value(element, rules, "color")
    if color_value is None:
        color: tuple[int, int, int] | None = (0, 0, 0)
    else:
        color = _color_from({"color": color_value}, "color")
        if color is None:
            return None, None
    background_value = _effective_value(element, rules, "background-color")
    if background_value is None:
        background: tuple[int, int, int] | None = (255, 255, 255)
    else:
        background = _color_from({"background-color": background_value}, "background-color")
        if background is None:
            return None, None
    return color, background


def find_gradient_spans(css: str) -> list[tuple[str, int]]:
    """(gradient inner text, offset) for each gradient() call, parens balanced."""
    spans = []
    for match in GRADIENT_RE.finditer(css):
        depth = 1
        index = match.end()
        while index < len(css) and depth > 0:
            if css[index] == "(":
                depth += 1
            elif css[index] == ")":
                depth -= 1
            index += 1
        spans.append((css[match.end() : index - 1], match.start()))
    return spans


def gradient_is_ai_default(inner: str) -> bool:
    colors: list[tuple[int, int, int]] = []
    for match in HEX_RE.finditer(inner):
        color = parse_color(match.group(0))
        if color is not None:
            colors.append(color)
    for match in RGB_RE.finditer(inner):
        color = parse_color(match.group(0))
        if color is not None:
            colors.append(color)
    for word in re.findall(r"[a-zA-Z]+", inner):
        if word.lower() in NAMED_COLORS:
            colors.append(NAMED_COLORS[word.lower()])
    return any(_is_purple(c) for c in colors) and any(_is_blue(c) for c in colors)


def check_page(html: str, css_texts: list[tuple[str, int]]) -> list[dict]:
    """css_texts: (css source, line number of its first line in its file)."""
    parser = PageParser()
    parser.feed(html)
    elements = iter_elements(parser.root)

    css_sources = list(css_texts)
    for content, start_line in parser.style_blocks:
        css_sources.append((content, start_line))
    rules: list[dict] = []
    for content, base_line in css_sources:
        rules.extend(parse_css_rules(content, base_line))

    findings: list[dict] = []

    # DA001: text contrast below 4.5:1.
    for element in elements:
        if element.tag in {"document", "html", "head", "style", "script"}:
            continue
        if not element.text.strip():
            continue
        color, background = resolve_colors(element, rules)
        if color is None or background is None:
            continue
        ratio = contrast_ratio(color, background)
        if ratio < 4.5:
            findings.append(
                {
                    "id": "DA001",
                    "severity": "error",
                    "line": element.line,
                    "message": (
                        f"{element.label()} text #{color[0]:02x}{color[1]:02x}{color[2]:02x} "
                        f"on #{background[0]:02x}{background[1]:02x}{background[2]:02x} "
                        f"has contrast {ratio:.2f}:1 (needs 4.5:1)."
                    ),
                }
            )

    # DA002: default system font stack only, or no font-family at all.
    font_families: list[str] = []
    for content, _ in css_sources:
        font_families.extend(FONT_FAMILY_RE.findall(content))
    for element in elements:
        if "style" in element.attrs:
            font_families.extend(FONT_FAMILY_RE.findall(element.attrs["style"]))
    if not font_families:
        findings.append(
            {
                "id": "DA002",
                "severity": "warn",
                "line": 1,
                "message": "No font-family anywhere: the page uses the browser default font.",
            }
        )
    elif all(
        all(
            token.strip().strip("\"'").lower() in SYSTEM_FONT_TOKENS
            for token in family.split(",")
            if token.strip()
        )
        for family in font_families
    ):
        findings.append(
            {
                "id": "DA002",
                "severity": "warn",
                "line": 1,
                "message": "Only default system font stacks: pick a named typeface for body or display.",
            }
        )

    # DA003: purple-to-blue AI-default gradient.
    for content, base_line in css_sources:
        for inner, offset in find_gradient_spans(content):
            if gradient_is_ai_default(inner):
                findings.append(
                    {
                        "id": "DA003",
                        "severity": "warn",
                        "line": base_line + content[:offset].count("\n"),
                        "message": "Purple-to-blue gradient: the AI default. Pick a gradient on purpose, or none.",
                    }
                )

    # DA004: more than 3 distinct px font sizes.
    sizes: set[float] = set()
    for content, _ in css_sources:
        sizes.update(float(value) for value in FONT_SIZE_RE.findall(content))
    for element in elements:
        if "style" in element.attrs:
            sizes.update(float(value) for value in FONT_SIZE_RE.findall(element.attrs["style"]))
    if len(sizes) > 3:
        findings.append(
            {
                "id": "DA004",
                "severity": "warn",
                "line": 1,
                "message": f"{len(sizes)} distinct px font sizes ({', '.join(str(int(s)) if s.is_integer() else str(s) for s in sorted(sizes))}px): keep it to 3.",
            }
        )

    # DA005: <img> without an alt attribute.
    for element in elements:
        if element.tag == "img" and "alt" not in element.attrs:
            findings.append(
                {
                    "id": "DA005",
                    "severity": "warn",
                    "line": element.line,
                    "message": f"{element.label()} has no alt attribute: say what the image shows.",
                }
            )

    # DA006: <h1> count is not exactly one.
    h1_count = sum(1 for element in elements if element.tag == "h1")
    if h1_count == 0:
        findings.append(
            {
                "id": "DA006",
                "severity": "warn",
                "line": 1,
                "message": "No <h1> on the page: give it one main heading.",
            }
        )
    elif h1_count > 1:
        findings.append(
            {
                "id": "DA006",
                "severity": "warn",
                "line": 1,
                "message": f"{h1_count} <h1> elements: a page has one main heading.",
            }
        )

    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="design-audit",
        description="Audit an HTML page for contrast, typography and the generic AI look.",
    )
    parser.add_argument("page", help="path to the HTML file")
    parser.add_argument("--css", help="path to a linked CSS file")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    page_path = pathlib.Path(args.page)
    if not page_path.is_file():
        print(f"design-audit: not a file: {args.page}", file=sys.stderr)
        return 1
    css_texts: list[tuple[str, int]] = []
    if args.css:
        css_path = pathlib.Path(args.css)
        if not css_path.is_file():
            print(f"design-audit: not a file: {args.css}", file=sys.stderr)
            return 1
        css_texts.append((css_path.read_text(errors="ignore"), 1))
    findings = check_page(page_path.read_text(errors="ignore"), css_texts)

    if args.format == "json":
        print(json.dumps(findings, indent=2))
    else:
        for finding in findings:
            print(f"{finding['id']} [{finding['severity']}] line {finding['line']}: {finding['message']}")
        if findings:
            errors = sum(1 for f in findings if f["severity"] == "error")
            print(f"{len(findings)} finding(s), {errors} error(s)")
        else:
            print("Page is clean.")
    return 2 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
