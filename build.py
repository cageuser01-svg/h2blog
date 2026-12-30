#!/usr/bin/env python3
"""Static site generator for H2 — minimalist black & white theme.

Routes generated:
    /                    home
    /blog/               security research articles (posts/*.md)
    /ctf-writeups/       CTF writeups (ctf-writeups/*.md)
    /grass/              personal page
    /<section>/<slug>/   individual articles

Run:
    python3 build.py
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
CTF_DIR = ROOT / "ctf-writeups"

SITE: dict[str, str] = {
    "name": "H2",
    "author": "Hamid Reza Anami",
    "nickname": "H2",
    "email": "cageuser01@gmail.com",
    "github": "https://github.com/cageuser01-svg",
    "x": "https://x.com/l1unter",
    "monster": "https://www.monsterenergy.com/",
    "url": "https://cageuser01-svg.github.io/h2blog",
    "description": "Hamid Reza Anami (H2) — security researcher.",
}

SITE_BASE = urlparse(SITE["url"]).path.rstrip("/")
ASSET_BASE = SITE_BASE + "/"

SECTIONS: list["Section"] = []


@dataclass
class Section:
    key: str
    route: str
    directory: Path
    label: str
    description: str
    back_label: str


def _make_sections() -> list[Section]:
    return [
        Section(
            key="blog",
            route="blog",
            directory=POSTS_DIR,
            label="Blog",
            description="Security research, deep dives, and things I learn along the way.",
            back_label="blog",
        ),
        Section(
            key="ctf",
            route="ctf-writeups",
            directory=CTF_DIR,
            label="CTF Writeups",
            description="CTF writeups and solved challenges.",
            back_label="ctf-writeups",
        ),
    ]


SECTIONS.extend(_make_sections())

LINK_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" class="icon-link" aria-hidden="true">'
    '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"></path>'
    '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"></path>'
    "</svg>"
)
CHECK_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" class="icon-check" aria-hidden="true">'
    '<path d="M20 6 9 17l-5-5"></path>'
    "</svg>"
)
ARROW_LEFT = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" class="back-icon" aria-hidden="true">'
    '<path d="m12 19-7-7 7-7"></path>'
    '<path d="M19 12H5"></path>'
    "</svg>"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def slugify(value: str, fallback: str = "item") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).strip().lower()).strip("-")
    return slug or fallback


def rel_href(from_page_rel: str, to_rel: str) -> str:
    target = (ROOT / to_rel).resolve()
    return os.path.relpath(target, (ROOT / from_page_rel).resolve().parent).replace(os.sep, "/")


def rel_dir(from_page_rel: str, dir_rel: str) -> str:
    target = (ROOT / dir_rel).resolve()
    rel = os.path.relpath(target, (ROOT / from_page_rel).resolve().parent).replace(os.sep, "/")
    if not rel.endswith("/"):
        rel += "/"
    return rel


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def safe_url(url: str) -> str | None:
    u = (url or "").strip()
    if not u or any(ch in u for ch in ("\n", "\r", "\x00")):
        return None
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", u)
    if m:
        if m.group(1).lower() not in {"http", "https", "mailto"}:
            return None
        return u
    if u.startswith("//"):
        return None
    return u


def human_date(iso: str) -> str:
    try:
        dt = datetime.strptime(iso[:10], "%Y-%m-%d")
        return f"{dt.strftime('%B')} {dt.day}, {dt.year}"
    except Exception:
        return iso


def xml_escape(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


# ---------------------------------------------------------------------------
# Frontmatter
# ---------------------------------------------------------------------------

def _parse_scalar(value: str) -> Any:
    v = value.strip()
    if v == "":
        return ""
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in re.split(r",(?=(?:[^\"']|[\"'][^\"']*[\"'])*$)", inner)]
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        q = v[0]
        inner = v[1:-1]
        if q == '"':
            try:
                return json.loads(v)
            except Exception:
                return inner
        return inner.replace("''", "'")
    low = v.lower()
    if low in {"true", "yes"}:
        return True
    if low in {"false", "no"}:
        return False
    if low in {"null", "none", "~"}:
        return None
    return v


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in {"---", "..."}:
            end = i
            break
    if end is None:
        return {}, text
    meta: dict[str, Any] = {}
    key: str | None = None
    for raw in lines[1:end]:
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\s+-\s+", line) and key is not None:
            if not isinstance(meta.get(key), list):
                meta[key] = []
            meta[key].append(_parse_scalar(re.sub(r"^\s+-\s+", "", line)))
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
        if m:
            key = m.group(1)
            value = m.group(2)
            meta[key] = [] if value.strip() == "" and key in {"tags", "references"} else _parse_scalar(value)
        elif key is not None and isinstance(meta.get(key), str):
            meta[key] = (meta[key] + " " + line.strip()).strip()
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return meta, body


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

INLINE_RE = re.compile(
    r"`([^`]+)`"
    r"|\*\*(.+?)\*\*"
    r"|\*([^\s*](?:[^*\n]*[^\s*])?)\*"
    r"|(?<![A-Za-z0-9_])_([^_\n]+?)_(?![A-Za-z0-9_])"
    r"|\[([^\]]+)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)"
)
LIST_ITEM_RE = re.compile(r"^([ \t]*)([-*+]|\d+[.)])\s+(.*)$")
IMAGE_LINE_RE = re.compile(r'^!\[([^\]]*)\]\((\S+?)(?:\s+"([^"]*)")?\)\s*$')


def render_inline(raw: str) -> str:
    out: list[str] = []
    pos = 0
    for m in INLINE_RE.finditer(raw):
        out.append(esc(raw[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f'<code class="inline-code" dir="ltr">{esc(m.group(1))}</code>')
        elif m.group(2) is not None:
            out.append(f"<strong>{render_inline(m.group(2))}</strong>")
        elif m.group(3) is not None:
            out.append(f"<em>{render_inline(m.group(3))}</em>")
        elif m.group(4) is not None:
            out.append(f"<em>{render_inline(m.group(4))}</em>")
        else:
            text, url = m.group(5), m.group(6)
            safe = safe_url(url)
            if safe:
                external = ' target="_blank" rel="noopener noreferrer"' if re.match(r"^https?://", safe, re.I) else ""
                out.append(f'<a class="article-link" href="{esc(safe)}"{external}>{render_inline(text)}</a>')
            else:
                out.append(esc(m.group(0)))
        pos = m.end()
    out.append(esc(raw[pos:]))
    return "".join(out)


def _render_list_items(items: list[tuple[int, str, str]], index: int, indent: int) -> tuple[str, int]:
    ordered = items[index][1][0].isdigit()
    tag = "ol" if ordered else "ul"
    start_attr = ""
    if ordered:
        number = int(re.match(r"\d+", items[index][1]).group(0))
        if number != 1:
            start_attr = f' start="{number}"'
    out = [f"<{tag}{start_attr}>"]
    while index < len(items):
        item_indent, marker, content = items[index]
        if item_indent != indent or marker[0].isdigit() != ordered:
            break
        out.append(f"<li>{render_inline(content)}")
        index += 1
        while index < len(items) and items[index][0] > indent:
            child_html, index = _render_list_items(items, index, items[index][0])
            out.append(child_html)
        out.append("</li>")
    out.append(f"</{tag}>")
    return "".join(out), index


def render_markdown(text: str) -> tuple[str, list[tuple[int, str, str]]]:
    """Render an escaped Markdown subset. Returns (html, headings[(level, text, id)])."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    headings: list[tuple[int, str, str]] = []
    used_ids: set[str] = set()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        fence = re.match(r"^\s*```\s*([A-Za-z0-9_+#.-]*)\s*$", line)
        if fence:
            lang = fence.group(1).strip().lower()
            code_lines: list[str] = []
            i += 1
            while i < n and not re.match(r"^\s*```\s*$", lines[i]):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            code = "\n".join(code_lines)
            if code_lines:
                code += "\n"
            lang_attr = f' class="language-{esc(lang)}"' if lang else ""
            out.append(f"<pre><code{lang_attr}>{esc(code)}</code></pre>")
            continue

        if not stripped:
            i += 1
            continue

        if re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", line):
            out.append("<hr>")
            i += 1
            continue

        img = IMAGE_LINE_RE.match(stripped)
        if img:
            src = safe_url(img.group(2))
            alt = img.group(1)
            caption = (img.group(3) or "").strip()
            i += 1
            if not src:
                out.append(f"<p>{esc(stripped)}</p>")
                continue
            if caption:
                is_gif = src.split("?")[0].lower().endswith(".gif")
                img_tag = (
                    f'<img src="{esc(src)}" alt="{esc(alt)}" loading="lazy" '
                    f'decoding="async" class="w-full h-auto image-caption">'
                )
                media = f'<div class="article-gif-frame">{img_tag}</div>' if is_gif else img_tag
                out.append(
                    f'<figure class="article-figure">{media}'
                    f"<figcaption>{render_inline(caption)}</figcaption></figure>"
                )
            else:
                out.append(
                    f'<p><img src="{esc(src)}" alt="{esc(alt)}" loading="lazy" decoding="async"></p>'
                )
            continue

        h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            level = len(h.group(1))
            content = h.group(2).strip()
            if level == 1:
                level = 2
            level = min(max(level, 2), 6)
            mdx_level = level - 1
            plain = strip_markdown(content)
            base = slugify(plain, fallback="section")
            hid = base
            suffix = 2
            while hid in used_ids:
                hid = f"{base}-{suffix}"
                suffix += 1
            used_ids.add(hid)
            headings.append((level, plain, hid))
            out.append(
                f'<h{level} class="mdx-heading mdx-heading-level-{mdx_level}" id="{esc(hid)}">'
                f'<button type="button" class="heading-copy-button" '
                f'aria-label="Copy link to this section" data-anchor="{esc(hid)}">'
                f'<span class="heading-icon" aria-hidden="true">{LINK_ICON}{CHECK_ICON}</span>'
                f"{render_inline(content)}"
                f'<span class="sr-only" role="status" aria-live="polite"></span>'
                f"</button></h{level}>"
            )
            i += 1
            continue

        if re.match(r"^\s*>\s?", line):
            quote_lines: list[str] = []
            while i < n and re.match(r"^\s*>\s?", lines[i]):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            qtext = " ".join(quote_lines).strip()
            out.append(f"<blockquote>{render_inline(qtext)}</blockquote>")
            continue

        if LIST_ITEM_RE.match(line):
            list_items: list[tuple[int, str, str]] = []
            while i < n:
                m_item = LIST_ITEM_RE.match(lines[i])
                if not m_item:
                    break
                indent = len(m_item.group(1).expandtabs(2))
                list_items.append((indent, m_item.group(2), m_item.group(3).strip()))
                i += 1
            pos = 0
            while pos < len(list_items):
                list_html, next_pos = _render_list_items(list_items, pos, list_items[pos][0])
                out.append(list_html)
                if next_pos <= pos:
                    break
                pos = next_pos
            continue

        para: list[str] = []
        while i < n:
            cur = lines[i]
            if not cur.strip():
                break
            if para and (
                re.match(r"^\s*```", cur)
                or re.match(r"^#{1,6}\s+", cur)
                or re.match(r"^\s*>\s?", cur)
                or re.match(r"^\s*[-*+]\s+", cur)
                or re.match(r"^\s*\d+[.)]\s+", cur)
                or re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", cur)
                or IMAGE_LINE_RE.match(cur.strip())
            ):
                break
            para.append(cur.strip())
            i += 1
        text_para = " ".join(para).strip()
        if text_para:
            out.append(f"<p>{render_inline(text_para)}</p>")
    return "\n".join(out), headings


def strip_markdown(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*_\-]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def excerpt_from(body: str, limit: int = 210) -> str:
    for para in re.split(r"\n\s*\n", body):
        clean = strip_markdown(para)
        if clean and not clean.startswith("```"):
            if len(clean) <= limit:
                return clean
            return clean[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return ""


# ---------------------------------------------------------------------------
# Content model
# ---------------------------------------------------------------------------

@dataclass
class Post:
    section_key: str
    slug: str
    title: str
    date: str
    description: str
    tags: list[str]
    body: str
    body_html: str
    headings: list[tuple[int, str, str]] = field(default_factory=list)
    excerpt: str = ""
    words: int = 0
    source: str = ""


def section_by_key(key: str) -> Section:
    for section in SECTIONS:
        if section.key == key:
            return section
    raise KeyError(key)


def load_section_posts(section: Section) -> list[Post]:
    posts: list[Post] = []
    if not section.directory.exists():
        return posts
    seen_slugs: set[str] = set()
    for path in sorted(section.directory.glob("*.md")):
        if path.name.startswith("."):
            continue
        meta, body = parse_frontmatter(read_text(path))
        title = str(meta.get("title") or path.stem.replace("-", " ").title()).strip()
        # Remove a leading H1 that duplicates the title.
        body_lines = body.splitlines()
        while body_lines and not body_lines[0].strip():
            body_lines.pop(0)
        if body_lines and re.match(r"^#\s+", body_lines[0]):
            body_lines.pop(0)
            while body_lines and not body_lines[0].strip():
                body_lines.pop(0)
        body = "\n".join(body_lines).strip() + "\n"

        date = str(meta.get("date") or "")
        if not date:
            date = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d")
        m_date = re.match(r"^(\d{4}-\d{2}-\d{2})", date.strip())
        date = m_date.group(1) if m_date else date.strip()

        slug = slugify(str(meta.get("slug") or path.stem), fallback="post")
        while slug in seen_slugs:
            slug += "-2"
        seen_slugs.add(slug)

        tags_raw = meta.get("tags") or []
        if isinstance(tags_raw, str):
            tags = [tags_raw] if tags_raw else []
        elif isinstance(tags_raw, list):
            tags = [str(t) for t in tags_raw if str(t).strip()]
        else:
            tags = []

        body_html, headings = render_markdown(body)
        words = len(strip_markdown(body).split())
        description = str(meta.get("description") or "").strip()
        if not description:
            description = excerpt_from(body, 160) or title
        posts.append(
            Post(
                section_key=section.key,
                slug=slug,
                title=title,
                date=date,
                description=description,
                tags=tags,
                body=body,
                body_html=body_html,
                headings=headings,
                excerpt=excerpt_from(body),
                words=words,
                source=str(meta.get("source") or "").strip(),
            )
        )
    posts.sort(key=lambda p: (p.date, p.title.lower()), reverse=True)
    return posts


# ---------------------------------------------------------------------------
# Shared HTML pieces
# ---------------------------------------------------------------------------

def page_head(
    title: str,
    description: str,
    page_rel: str,
    canonical_rel: str = "",
    asset_base: str | None = None,
) -> str:
    if asset_base is not None:
        css = esc(asset_base + "theme.css")
        font = esc(asset_base + "assets/fonts/InterVariable.woff2")
        favicon = esc(asset_base + "assets/favicon.svg")
    else:
        css = esc(rel_href(page_rel, "theme.css"))
        font = esc(rel_href(page_rel, "assets/fonts/InterVariable.woff2"))
        favicon = esc(rel_href(page_rel, "assets/favicon.svg"))
    canonical = f"{SITE['url']}/{canonical_rel}" if canonical_rel else f"{SITE['url']}/"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="author" content="{esc(SITE['author'])}">
<meta name="application-name" content="{esc(SITE['name'])}">
<meta name="robots" content="index, follow">
<meta name="format-detection" content="telephone=no, address=no, email=no">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:site_name" content="{esc(SITE['name'])}">
<meta property="og:type" content="website">
<meta name="twitter:card" content="summary">
<meta name="twitter:creator" content="@l1unter">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<link rel="icon" href="{favicon}" type="image/svg+xml">
<link rel="preload" href="{font}" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{css}">
</head>
<body>
"""


def flip_link(href: str, text: str) -> str:
    letters = "".join(
        f'<span class="flip-letter" style="transition-delay:{i * 40}ms">{esc(ch)}</span>'
        for i, ch in enumerate(text)
    )
    return (
        f'<a class="flip-link" href="{esc(href)}">'
        f'<span class="flip-text">'
        f'<span class="sr-only">{esc(text)}</span>'
        f'<span aria-hidden="true" class="flip-letters">{letters}</span>'
        f"</span></a>"
    )


def logo_reveal(
    page_rel: str,
    alt: str,
    img_rel: str,
    spark: str,
    sparks: list[str] | None = None,
    inline: bool = False,
) -> str:
    src = esc(rel_href(page_rel, img_rel))
    style = f"--logo-spark-color:{spark};"
    if sparks:
        for i, color in enumerate(sparks, 1):
            style += f"--logo-spark-color-{i}:{color};"
    particles = '<span class="logo-fire-particle"></span>' * 14
    cls = "logo-reveal-container" + (" logo-inline" if inline else "")
    return (
        f'<span class="{cls}" style="width:20px;height:20px;{style}" tabindex="0" role="img" aria-label="{esc(alt)}">'
        f'<span class="logo-fire-particles" aria-hidden="true">{particles}</span>'
        f'<span class="logo-reveal-visual">'
        f'<img alt="{esc(alt)}" loading="lazy" decoding="async" class="logo-image-gray" src="{src}">'
        f'<span class="logo-color-mask"><img alt="" aria-hidden="true" loading="lazy" decoding="async" src="{src}"></span>'
        f"</span></span>"
    )


def social_links_html(page_rel: str) -> str:
    github = (
        f'<a target="_blank" rel="noopener noreferrer" aria-label="GitHub profile" '
        f'data-tooltip="GitHub" class="logo-interaction social-logo-link" '
        f'href="{esc(SITE["github"])}">'
        f'{logo_reveal(page_rel, "GitHub", "assets/logos/github.svg", "#758CA3")}</a>'
    )
    x = (
        f'<a target="_blank" rel="noopener noreferrer" aria-label="X profile" '
        f'data-tooltip="X" data-x-trigger="true" class="logo-interaction social-logo-link" '
        f'href="{esc(SITE["x"])}">'
        f'{logo_reveal(page_rel, "X", "assets/logos/x.svg", "#FFFFFF")}</a>'
    )
    email = (
        f'<a aria-label="Email Hamid" data-tooltip="Email" class="logo-interaction social-logo-link" '
        f'href="mailto:{esc(SITE["email"])}">'
        f'{logo_reveal(page_rel, "Email", "assets/logos/gmail.svg", "#ffffff", ["#EA4335", "#4285F4", "#FBBC04", "#34A853"])}</a>'
    )
    monster = (
        f'<a target="_blank" rel="noopener noreferrer" aria-label="Monster Energy" '
        f'data-tooltip="Monster" class="logo-interaction social-logo-link" '
        f'href="{esc(SITE["monster"])}">'
        f'{logo_reveal(page_rel, "Monster", "assets/logos/monster.svg", "#9DFF1F")}</a>'
    )
    return github + x + email + monster


def back_link_html(page_rel: str, target_dir_rel: str, label: str) -> str:
    href = rel_dir(page_rel, target_dir_rel)
    return (
        f'<div class="back-wrap">'
        f'<a class="back-link" href="{esc(href)}">{ARROW_LEFT} {esc(label)}</a>'
        f"</div>"
    )


DOG_SVG = """\
<svg class="dog" viewBox="0 0 24 24" aria-hidden="true" shape-rendering="crispEdges">
<g class="dog-tail">
<path fill="#c98f4f" d="M17 14h3v2h2v6h-1v1h-5v-2h3v-4h-2z"/>
<path fill="#f3d2a2" d="M20 21h2v1h1v1h-4v-1h1z"/>
</g>
<path fill="#d9a05b" d="M8 12h9v2h2v7h-2v2H6v-2H5v-5h3z"/>
<path fill="#bd8244" d="M6 17h2v4h4v2H6v-2H5v-3h1zm10-3h2v7h-3v-2h1z"/>
<rect x="10" y="15" width="4" height="6" fill="#f3d2a2"/>
<path fill="#f3d2a2" d="M9 21h4v2H9zm6 0h4v2h-4z"/>
<path fill="#e05555" d="M7 14h10v1h-1v1H8v-1H7z"/>
<rect x="11" y="16" width="2" height="2" fill="#ffd166"/>
<g class="dog-head">
<rect x="7" y="2" width="10" height="1" fill="#d9a05b"/>
<rect x="6" y="3" width="12" height="11" fill="#d9a05b"/>
<rect x="7" y="3" width="10" height="1" fill="#e3b373"/>
<rect x="4" y="4" width="3" height="8" fill="#9c6b3c"/>
<rect x="5" y="12" width="2" height="1" fill="#9c6b3c"/>
<rect x="17" y="4" width="3" height="8" fill="#9c6b3c"/>
<rect x="17" y="12" width="2" height="1" fill="#9c6b3c"/>
<rect x="5" y="6" width="1" height="4" fill="#b97a3c"/>
<rect x="18" y="6" width="1" height="4" fill="#b97a3c"/>
<rect x="8" y="9" width="8" height="4" fill="#fff0d6"/>
<rect x="7" y="10" width="1" height="2" fill="#fff0d6"/>
<rect x="16" y="10" width="1" height="2" fill="#fff0d6"/>
<rect x="8" y="7" width="2" height="2" fill="#3c2f2a"/>
<rect x="14" y="7" width="2" height="2" fill="#3c2f2a"/>
<rect x="11" y="9" width="2" height="2" fill="#3c2f2a"/>
<rect class="dog-tongue" x="11" y="11" width="2" height="3" fill="#ed9da9"/>
</g>
<g class="dog-paw">
<rect x="12" y="15" width="4" height="5" fill="#bd8244"/>
<path fill="#fff0d6" d="M11 14h4v3h-1v2h-2v-2h-1z"/>
<rect x="12" y="14" width="2" height="1" fill="#ecc1c5"/>
</g>
</svg>"""


def dog_button_html() -> str:
    return (
        '<button type="button" class="dog-trigger" aria-label="Pet Dog">'
        f"{DOG_SVG}"
        "</button>"
    )


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def build_home() -> str:
    page_rel = "index.html"
    blog_href = rel_dir(page_rel, "blog")
    ctf_href = rel_dir(page_rel, "ctf-writeups")
    grass_href = rel_dir(page_rel, "grass")
    site_js = esc(rel_href(page_rel, "assets/site.js"))
    x_inline = (
        f'<a target="_blank" rel="noopener noreferrer" aria-label="X" '
        f'data-x-trigger="true" class="logo-interaction" href="{esc(SITE["x"])}">'
        f'{logo_reveal(page_rel, "X", "assets/logos/x.svg", "#FFFFFF", inline=True)}</a>'
    )
    head = page_head("H2", SITE["description"], page_rel)
    return head + f"""<main class="site-main">
<div class="home-page" data-home-page="true">
<div class="home-wrap">
<div class="home-prose">
<h1 class="line-slide-in line-delay-1 home-name">Hamid Reza Anami</h1>
<p class="line-slide-in line-delay-3">I&#x27;m known as H2 — a security researcher on the clock, and a CTF player off the clock.</p>
<p class="line-slide-in line-delay-4">Sometimes I write on {flip_link(blog_href, "/blog")}, where I share security research, bug bounty notes, and whatever I&#x27;m digging into.</p>
<p class="line-slide-in line-delay-5">More stuff lives in {flip_link(ctf_href, "/ctf-writeups")}, {flip_link(grass_href, "/grass")}, and on {x_inline} as @l1unter.</p>
<div class="social-row line-slide-in line-delay-7">
{social_links_html(page_rel)}
</div>
</div>
</div>
</div>
</main>
<script src="{site_js}" defer></script>
</body>
</html>
"""


def build_grass() -> str:
    page_rel = "grass/index.html"
    site_js = esc(rel_href(page_rel, "assets/site.js"))
    head = page_head(
        "Grass",
        "What I do away from the keyboard.",
        page_rel,
        canonical_rel="grass/",
    )
    dog = (
        '<span class="dog-name">'
        f"{dog_button_html()}Dog</span>"
    )
    return head + f"""<main class="site-main">
<div class="center-page">
<div class="center-wrap">
<div class="grass-inner">
<div class="grass-prose">
<h1 class="article-list-item line-delay-1 grass-heading">Sometimes I touch grass</h1>
<p class="article-list-item line-delay-2">I live in Dota 2.</p>
<p class="article-list-item line-delay-3">I&#x27;m into martial arts and tech typeshit.</p>
<p class="article-list-item line-delay-4">And I love my dog, {dog}.</p>
</div>
{back_link_html(page_rel, "", "home")}
</div>
</div>
</div>
</main>
<script src="{site_js}" defer></script>
</body>
</html>
"""


def build_listing(section: Section, posts: list[Post]) -> str:
    page_rel = f"{section.route}/index.html"
    site_js = esc(rel_href(page_rel, "assets/site.js"))
    head = page_head(
        section.label,
        section.description,
        page_rel,
        canonical_rel=f"{section.route}/",
    )
    if posts:
        years: list[str] = []
        for post in posts:
            year = post.date[:4] if re.match(r"^\d{4}", post.date) else "Undated"
            if year not in years:
                years.append(year)
        year_blocks: list[str] = []
        for y_idx, year in enumerate(years):
            year_posts = [p for p in posts if (p.date[:4] if re.match(r"^\d{4}", p.date) else "Undated") == year]
            section_delay = y_idx * 60
            items: list[str] = []
            for i, post in enumerate(year_posts):
                delay = section_delay + 45 * (i + 1)
                border = " border-b" if i < len(year_posts) - 1 else ""
                items.append(
                    f'<div class="article-list-item{border}" style="animation-delay:{delay}ms">'
                    f'<a class="list-link" href="{esc(post.slug)}/">'
                    f'<div class="list-row"><div class="list-copy">'
                    f'<h2 class="list-title">{esc(post.title)}</h2>'
                    f'<time class="list-date" datetime="{esc(post.date)}">{esc(human_date(post.date))}</time>'
                    f"</div></div></a></div>"
                )
            year_blocks.append(
                f'<div class="year-section" style="animation-delay:{section_delay}ms">'
                f'<h2 class="year-heading">{esc(year)}</h2>'
                f'<div class="year-items">{"".join(items)}</div>'
                f"</div>"
            )
        body_html = f'<div class="years">{"".join(year_blocks)}</div>'
    else:
        body_html = '<p class="empty-state">Nothing here yet.</p>'

    return head + f"""<main class="site-main">
<div class="list-page">
<div class="list-wrap">
<div class="page-fade-in">
<h1 class="sr-only">{esc(section.label)}</h1>
<section class="listing">
{body_html}
</section>
{back_link_html(page_rel, "", "home")}
</div>
</div>
</div>
</main>
<script src="{site_js}" defer></script>
</body>
</html>
"""


def build_article(section: Section, post: Post) -> str:
    page_rel = f"{section.route}/{post.slug}/index.html"
    canonical_rel = f"{section.route}/{post.slug}/"
    head = page_head(post.title, post.description, page_rel, canonical_rel=canonical_rel)
    hljs_src = esc(rel_href(page_rel, "assets/vendor/highlight.min.js"))
    hljs_http_src = esc(rel_href(page_rel, "assets/vendor/hljs-http.min.js"))
    site_js = esc(rel_href(page_rel, "assets/site.js"))
    source_html = ""
    if post.source:
        safe_source = safe_url(post.source)
        if safe_source:
            parsed_source = urlparse(safe_source)
            source_label = (parsed_source.netloc + parsed_source.path).rstrip("/") or safe_source
            source_html = (
                f'<a class="article-source" href="{esc(safe_source)}" target="_blank" '
                f'rel="noopener noreferrer">Source: {esc(source_label)}</a>'
            )
    return head + f"""<div class="reading-progress" aria-hidden="true"><div class="reading-progress-bar"></div></div>
<main class="site-main">
<div class="article-outer">
<div class="article-shell">
<div data-article-page="true" class="article-page-wrap">
<div class="page-fade-in">
<article class="article-page article-page-flat">
<header class="article-header">
<h1 class="article-title">{esc(post.title)}</h1>
<time class="article-date" datetime="{esc(post.date)}">{esc(human_date(post.date))}</time>
{source_html}
</header>
<div class="article-prose">
{post.body_html}
</div>
</article>
</div>
{back_link_html(page_rel, section.route, section.back_label)}
</div>
</div>
</div>
</main>
<script src="{hljs_src}" defer></script>
<script src="{hljs_http_src}" defer></script>
<script src="{site_js}" defer></script>
</body>
</html>
"""


def build_404() -> str:
    page_rel = "404.html"
    head = page_head(
        "404",
        "Page not found.",
        page_rel,
        asset_base=ASSET_BASE,
    )
    site_js = esc(ASSET_BASE + "assets/site.js")
    dog = f'<span class="dog-name">{dog_button_html()}Dog</span>'
    return head + f"""<main class="site-main">
<div class="home-page" data-home-page="true">
<div class="home-wrap">
<div class="home-prose">
<h1 class="line-slide-in line-delay-1 home-name">404</h1>
<p class="line-slide-in line-delay-3">This page wandered off.</p>
<p class="line-slide-in line-delay-4">Maybe {dog} buried it. Try {flip_link(esc(ASSET_BASE + "blog/"), "/blog")} or {flip_link(esc(ASSET_BASE + "ctf-writeups/"), "/ctf-writeups")}, or head {flip_link(esc(ASSET_BASE), "home")}.</p>
</div>
</div>
</div>
</main>
<script src="{site_js}" defer></script>
</body>
</html>
"""


def build_feed(all_posts: list[tuple[Section, Post]]) -> str:
    items: list[str] = []
    for section, post in all_posts:
        link = f"{SITE['url']}/{section.route}/{post.slug}/"
        try:
            dt = datetime.strptime(post.date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            pub = dt.strftime("%a, %d %b %Y 00:00:00 +0000")
        except Exception:
            pub = ""
        items.append(
            "<item>"
            f"<title>{xml_escape(post.title)}</title>"
            f"<link>{xml_escape(link)}</link>"
            f'<guid isPermaLink="true">{xml_escape(link)}</guid>'
            + (f"<pubDate>{xml_escape(pub)}</pubDate>" if pub else "")
            + f"<description>{xml_escape(post.description)}</description>"
            "</item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        f"<title>{xml_escape(SITE['name'])}</title>"
        f"<link>{xml_escape(SITE['url'])}/</link>"
        f"<description>{xml_escape(SITE['description'])}</description>"
        + "".join(items)
        + "</channel></rss>\n"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def clean_section_dirs(section: Section, posts: list[Post]) -> None:
    out_dir = ROOT / section.route
    if not out_dir.exists():
        return
    valid = {p.slug for p in posts}
    for child in out_dir.iterdir():
        if child.is_dir() and child.name not in valid:
            shutil.rmtree(child)


def main() -> int:
    posts_by_section: dict[str, list[Post]] = {}
    all_posts: list[tuple[Section, Post]] = []
    for section in SECTIONS:
        posts = load_section_posts(section)
        posts_by_section[section.key] = posts
        all_posts.extend((section, post) for post in posts)

    (ROOT / "index.html").write_text(build_home(), encoding="utf-8")
    (ROOT / "grass").mkdir(exist_ok=True)
    (ROOT / "grass" / "index.html").write_text(build_grass(), encoding="utf-8")
    (ROOT / "404.html").write_text(build_404(), encoding="utf-8")

    for section in SECTIONS:
        posts = posts_by_section[section.key]
        out_dir = ROOT / section.route
        out_dir.mkdir(exist_ok=True)
        clean_section_dirs(section, posts)
        (out_dir / "index.html").write_text(build_listing(section, posts), encoding="utf-8")
        for post in posts:
            post_dir = out_dir / post.slug
            post_dir.mkdir(exist_ok=True)
            (post_dir / "index.html").write_text(build_article(section, post), encoding="utf-8")

    (ROOT / "feed.xml").write_text(build_feed(all_posts), encoding="utf-8")

    counts = ", ".join(f"{s.route}: {len(posts_by_section[s.key])} posts" for s in SECTIONS)
    print(f"built: index.html, grass/index.html, {counts}, feed.xml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
