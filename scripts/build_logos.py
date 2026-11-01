#!/usr/bin/env python3
"""Rebuild logos.svg, the sprite of tool logos that the recap page references.

Logos come from LobeHub's MIT-licensed icon set (github.com/lobehub/lobe-icons);
the marks themselves belong to their owners. Each SVG is downloaded from a pinned
release, reduced to a whitelist of drawing elements and attributes (no scripts,
links or external references), and its ids are namespaced so logos can share a page.

    python scripts/build_logos.py
"""
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

VERSION = "1.95.1"
URL = "https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@{v}/icons/{slug}.svg"
# tool key in ai_recap.py -> LobeHub slug (a "-color" slug keeps the brand colors)
LOGOS = {
    "claude": "claudecode-color", "codex": "codex-color", "cursor": "cursor",
    "copilot": "githubcopilot", "copilot_cli": "githubcopilot", "opencode": "opencode",
    "kiro": "kiro-color", "gemini": "geminicli-color", "antigravity": "antigravity-color",
    "qwen": "qwen-color", "cline": "cline", "roo": "roocode", "kilo": "kilocode",
    "windsurf": "windsurf", "grok": "grok", "goose": "goose", "amp": "amp-color",
}
OUT = Path(__file__).resolve().parent.parent / "logos.svg"

SVG = "{http://www.w3.org/2000/svg}"
DRAW = {"g", "path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
RESOURCES = {"linearGradient", "radialGradient", "clipPath", "mask", "filter"}
INNER = {"stop", "feGaussianBlur", "feBlend", "feFlood", "feOffset", "feColorMatrix", "feComposite", "feMerge", "feMergeNode"}
ATTRS = set("""d fill fill-rule clip-rule fill-opacity opacity stroke stroke-width stroke-linecap stroke-linejoin
transform cx cy r rx ry x y width height x1 y1 x2 y2 points id offset stop-color stop-opacity gradientUnits
gradientTransform fx fy clip-path mask filter maskUnits filterUnits color-interpolation-filters stdDeviation
in in2 mode result flood-color flood-opacity values type operator dx dy""".split())


def clean_value(v, prefix):
    if re.search(r"javascript:|data:|expression\(", v, re.I):
        return None
    if "url(" in v:  # only same-document references, renamed into this logo's namespace
        if re.search(r"url\(\s*['\"]?(?!#)", v):
            return None
        v = re.sub(r"url\(\s*['\"]?#([\w.-]+)['\"]?\s*\)", lambda m: f"url(#{prefix}{m.group(1)})", v)
    return v


def copy(el, prefix, resources):
    tag = el.tag.replace(SVG, "")
    if tag not in DRAW | RESOURCES | INNER:
        return None
    out = ET.Element(tag)
    attrs = dict(el.attrib)
    for decl in attrs.pop("style", "").split(";"):  # keep style declarations that map to attributes
        if ":" in decl:
            k, v = (s.strip() for s in decl.split(":", 1))
            attrs.setdefault(k, v)
    for k, v in attrs.items():
        if k not in ATTRS:
            continue
        v = clean_value(v, prefix)
        if v is not None:
            out.set(k, prefix + v if k == "id" else v)
    for child in el:
        c = copy(child, prefix, resources)
        if c is not None:
            out.append(c)
    if tag in RESOURCES:  # hoisted to the sprite's <defs> so <use> clones can always resolve them
        resources.append(out)
        return None
    return out


def build():
    defs, symbols = [], []
    for key, slug in LOGOS.items():
        with urllib.request.urlopen(URL.format(v=VERSION, slug=slug), timeout=20) as r:
            root = ET.fromstring(r.read())
        prefix = f"lg-{key}-"
        sym = ET.Element("symbol", {"id": f"logo-{key}", "viewBox": root.get("viewBox", "0 0 24 24")})
        group = ET.SubElement(sym, "g")
        for k in ("fill", "fill-rule", "clip-rule"):
            if root.get(k):
                group.set(k, root.get(k))
        for child in root:
            if child.tag.replace(SVG, "") == "defs":
                for d in child:
                    copy(d, prefix, defs)
                continue
            c = copy(child, prefix, defs)
            if c is not None:
                group.append(c)
        symbols.append(sym)
        print(f"  {key:<12} {slug}")
    sprite = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "aria-hidden": "true", "focusable": "false",
                                "style": "position:absolute;width:0;height:0;overflow:hidden"})
    d = ET.SubElement(sprite, "defs")
    d.extend(defs)
    sprite.extend(symbols)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    header = f"<!-- Tool logos from LobeHub icons v{VERSION} (MIT, github.com/lobehub/lobe-icons). Trademarks belong to their owners. Built by scripts/build_logos.py -->\n"
    OUT.write_text(header + ET.tostring(sprite, encoding="unicode") + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    sys.exit(build())
