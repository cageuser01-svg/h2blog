#!/usr/bin/env python3
"""Static blog generator — Never More / Chrome Dreams style.

Usage:
    python3 build.py

Content lives in posts/*.md with YAML-like frontmatter. Running build.py
generates index.html, archive.html, about.html and posts/<slug>.html plus a
minimal RSS feed. No third-party dependencies, no JavaScript frameworks.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"

SITE: dict[str, str] = {
    "name": "Never More",
    "slug": "nevermore",
    "sub": "Security Research / Field Notes",
    "eyebrow": "Y2K ARCHIVE // SECURITY RESEARCH // EST. 2026",
    "tagline": "✦ THE ARCHIVE IS ONLINE /// PUBLIC DISPATCHES",
    "description": (
        "A personal field notebook for security notes, experiments, and the "
        "things learned along the way — no fluff, just the parts that mattered."
    ),
    "url": "https://cageuser01-svg.github.io/h2blog",
}

VULN_LABELS = {
    "rce": "RCE",
    "xss": "XSS",
    "auth": "Auth",
    "csrf": "CSRF",
    "idor": "IDOR",
    "ssrf": "SSRF",
    "sqli": "SQLi",
    "xxe": "XXE",
    "graphql": "GraphQL",
    "cloud-iam": "Cloud IAM",
    "browser-exploitation": "Browser Exploitation",
    "info-disclosure": "Info Disclosure",
    "file-upload": "File Upload",
    "php-security": "PHP Security",
    "ai-authz": "AI Authz",
    "fuzzing": "Fuzzing",
    "recon": "Recon",
    "path-traversal": "Path Traversal",
    "open-redirect": "Open Redirect",
    "deser": "Deserialization",
    "request-smuggling": "Request Smuggling",
    "cache-poisoning": "Cache Poisoning",
    "subdomain-takeover": "Subdomain Takeover",
    "mass-assignment": "Mass Assignment",
    "race-conditions": "Race Conditions",
    "access-control": "Access Control",
}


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


def vuln_label(vuln: str) -> str:
    key = slugify(vuln)
    if key in VULN_LABELS:
        return VULN_LABELS[key]
    if not vuln:
        return "Notes"
    return " ".join(w.upper() if len(w) <= 3 else w.capitalize() for w in key.split("-"))


def domain_from_source(source: str) -> str:
    m = re.search(r"https?://[^\s)\"']+", source or "")
    if not m:
        return source or "Source"
    host = (urlparse(m.group(0)).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host or source


def human_date(iso: str) -> str:
    try:
        dt = datetime.strptime(iso[:10], "%Y-%m-%d")
        return dt.strftime("%b %d, %Y").replace(" 0", " ")
    except Exception:
        return iso


# ---------------------------------------------------------------------------
# Frontmatter + Markdown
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
            meta[key] = [] if value.strip() == "" and key in {"tags", "skills", "references"} else _parse_scalar(value)
        elif key is not None and isinstance(meta.get(key), str):
            meta[key] = (meta[key] + " " + line.strip()).strip()
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return meta, body


INLINE_RE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)]+)\)")
LIST_ITEM_RE = re.compile(r"^([ \t]*)([-*+]|\d+[.)])\s+(.*)$")


def render_inline(raw: str) -> str:
    out: list[str] = []
    pos = 0
    for m in INLINE_RE.finditer(raw):
        out.append(esc(raw[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f'<code class="inline-code" dir="ltr">{esc(m.group(1))}</code>')
        elif m.group(2) is not None:
            out.append(f"<strong>{render_inline(m.group(2))}</strong>")
        else:
            text, url = m.group(3), m.group(4)
            safe = safe_url(url)
            if safe:
                external = ' target="_blank" rel="noopener noreferrer"' if re.match(r"^https?://", safe, re.I) else ""
                out.append(f'<a href="{esc(safe)}"{external}>{render_inline(text)}</a>')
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
    i = 0
    n = len(lines)
    heading_no = 0

    while i < n:
        line = lines[i]
        stripped = line.strip()

        fence = re.match(r"^\s*```(.*)$", line)
        if fence:
            code_lines: list[str] = []
            i += 1
            while i < n and not re.match(r"^\s*```\s*$", lines[i]):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            out.append(f'<pre dir="ltr"><code>{esc(chr(10).join(code_lines))}</code></pre>')
            continue

        if not stripped:
            i += 1
            continue

        if re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", line):
            out.append("<hr>")
            i += 1
            continue

        h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            level = len(h.group(1))
            content = h.group(2).strip()
            if level == 1:
                level = 2
            level = min(level, 6)
            heading_no += 1
            hid = f"sec-{heading_no}"
            headings.append((level, content, hid))
            out.append(f'<h{level} id="{hid}">{render_inline(content)}</h{level}>')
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
# Post model
# ---------------------------------------------------------------------------

@dataclass
class Post:
    slug: str
    title: str
    date: str
    vuln: str
    tags: list[str]
    source: str
    source_url: str
    source_label: str
    body: str
    body_html: str
    headings: list[tuple[int, str, str]] = field(default_factory=list)
    excerpt: str = ""
    words: int = 0

    @property
    def href(self) -> str:
        return f"posts/{self.slug}.html"

    @property
    def topic_slug(self) -> str:
        return slugify(self.vuln or "notes")

    @property
    def topic_label(self) -> str:
        return vuln_label(self.vuln)

    @property
    def read_min(self) -> int:
        return max(1, round(self.words / 200))


def load_posts() -> list[Post]:
    posts: list[Post] = []
    for path in sorted(POSTS_DIR.glob("*.md")):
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
        vuln = str(meta.get("vuln") or "notes").strip()
        raw_tags = meta.get("tags") or []
        if isinstance(raw_tags, str):
            raw_tags = [raw_tags]
        tags: list[str] = []
        for t in [*raw_tags, vuln]:
            t = str(t).strip()
            if t and t not in tags:
                tags.append(t)
        source = str(meta.get("source") or "").strip()
        urls = re.findall(r"https?://[^\s)\"']+", source)
        source_url = urls[0].rstrip(".,;") if urls else ""
        if source_url.lower().endswith(".html") is False and source.count("http") > 1:
            # Some sources list multiple URLs; keep the first as canonical.
            pass
        body_html, headings = render_markdown(body)
        posts.append(
            Post(
                slug=path.stem,
                title=title,
                date=date,
                vuln=vuln,
                tags=tags,
                source=source,
                source_url=source_url,
                source_label=domain_from_source(source),
                body=body,
                body_html=body_html,
                headings=headings,
                excerpt=excerpt_from(body),
                words=len(strip_markdown(body).split()),
            )
        )
    posts.sort(key=lambda p: (p.date, p.slug), reverse=True)
    return posts


# ---------------------------------------------------------------------------
# Page shell
# ---------------------------------------------------------------------------

NAV_ITEMS = [
    ("home", "Home", "index.html", "HM", "HOME"),
    ("archive", "Archive", "archive.html", "AR", "ARCH"),
    ("about", "About", "about.html", "AB", "ABOUT"),
]


def page_shell(page_rel: str, section_key: str, page_title: str, content_html: str,
               posts: list[Post], header_html: str = "") -> str:
    css_href = esc(rel_href(page_rel, "theme.css"))
    emblem_src = esc(rel_href(page_rel, "assets/chrome/emblem.jpg"))
    nav = []
    dock = []
    for key, label, target, code, short in NAV_ITEMS:
        href = esc(rel_href(page_rel, target))
        active = " active" if key == section_key else ""
        current = ' aria-current="page"' if key == section_key else ""
        nav.append(f'<a class="nav-pill{active}" href="{href}"{current}>{esc(label)}</a>')
        dock.append(
            f'<a class="dock-link{active}" href="{href}"{current}>'
            f"<b>{esc(code)}</b><span>{esc(short)}</span></a>"
        )
    dock.append('<span class="dock-line" aria-hidden="true"></span>')
    dock.append('<a class="dock-link" href="#top" aria-label="Back to top"><b>✦</b><span>TOP</span></a>')

    topics = {p.topic_slug for p in posts}
    top_pill = f"{len(posts)} posts · {len(topics)} topics"
    title_txt = f"{SITE['name']} — {page_title}" if page_title else SITE["name"]

    footer_nav = "".join(
        f'<a class="footer-link{" active" if key == section_key else ""}" href="{esc(rel_href(page_rel, target))}">{esc(label)}</a>'
        for key, label, target, _, _ in NAV_ITEMS
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title_txt)}</title>
<meta name="description" content="{esc(SITE['description'])}">
<link rel="stylesheet" href="{css_href}">
</head>
<body class="section-{esc(section_key)}" id="top">
<header class="topbar">
<div class="topbar-inner">
<a class="brand" href="{esc(rel_href(page_rel, 'index.html'))}"><span class="brand-orb"><img src="{emblem_src}" alt=""></span><span class="brand-text"><span class="brand-name">{esc(SITE['slug'])}</span><span class="brand-sub">{esc(SITE['sub'])}</span></span></a>
<nav class="nav-pills" aria-label="Blog sections">{''.join(nav)}</nav>
<div class="top-right"><span class="top-pill">{esc(top_pill)}</span><span class="rank-orb" aria-hidden="true">S</span></div>
</div>
</header>
<aside class="dock" aria-label="Quick navigation">{''.join(dock)}</aside>
<main class="page">
{header_html}
{content_html}
</main>
<footer class="site-footer">
<div class="footer-inner">
<div class="panel-double footer-panel">
<div class="footer-top">
<span class="footer-note"><span class="dot-green" aria-hidden="true"></span>Built from Markdown · No trackers · Static on GitHub Pages</span>
<nav class="footer-nav" aria-label="Footer sections">{footer_nav}</nav>
</div>
</div>
</div>
</footer>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------

def chip(count: int, label: str) -> str:
    return f'<span class="chip"><b>{count}</b><span>{esc(label)}</span></span>'


def post_card(post: Post, page_rel: str, index: int | None = None) -> str:
    href = esc(rel_href(page_rel, post.href))
    num = f'<span class="post-num">{index:02d}</span>' if index is not None else ""
    tags_html = "".join(f'<span class="post-tag">#{esc(slugify(t))}</span>' for t in post.tags[:5])
    search = " ".join([post.title, post.vuln, " ".join(post.tags), post.excerpt, post.source_label]).lower()
    data_tags = " ".join(sorted({post.topic_slug, *[slugify(t) for t in post.tags]}))
    return (
        f'<a class="item-card post-card" href="{href}" data-topic="{esc(post.topic_slug)}" data-tags="{esc(data_tags)}" data-search="{esc(search)}">'
        '<div class="post-card-top">'
        f'{num}<span class="vuln-pill">{esc(post.topic_label)}</span>'
        f'<time class="post-date" datetime="{esc(post.date)}">{esc(human_date(post.date))}</time>'
        "</div>"
        f'<h3 class="post-title">{esc(post.title)}</h3>'
        f'<p class="post-excerpt">{esc(post.excerpt)}</p>'
        f'<div class="post-tags">{tags_html}</div>'
        '<div class="post-card-foot">'
        f'<span class="post-meta">{post.read_min} min read</span>'
        '<span class="post-open">read dispatch →</span>'
        "</div></a>"
    )


def section_head(sig: str, title: str, count: str, note: str) -> str:
    return (
        '<div class="sec-head">'
        f'<span class="sig">◈ {esc(sig)}</span><h2>{esc(title)}</h2>'
        f'<span class="cnt">{esc(count)}</span><span class="note">{esc(note)}</span>'
        "</div>"
    )


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def build_index(posts: list[Post]) -> str:
    latest = posts[0] if posts else None
    topics: dict[str, list[Post]] = {}
    for p in posts:
        topics.setdefault(p.topic_slug, []).append(p)
    topic_rows = sorted(topics.items(), key=lambda kv: (-len(kv[1]), kv[0]))

    emblem_src = esc(rel_href("index.html", "assets/chrome/emblem.jpg"))
    splash_src = esc(rel_href("index.html", "assets/chrome/iridescent.jpg"))

    hero = (
        '<section class="hero">'
        '<span class="spark" style="left:56%;top:12%" aria-hidden="true">✦</span>'
        '<span class="spark s2" style="left:47%;top:24%" aria-hidden="true">✦</span>'
        '<span class="spark s3" style="left:60%;top:80%" aria-hidden="true">✦</span>'
        '<span class="spark s2" style="left:92%;top:14%" aria-hidden="true">✦</span>'
        '<span class="spark" style="left:52%;top:63%" aria-hidden="true">✦</span>'
        f'<div class="hero-art"><img src="{emblem_src}" alt="Glowing chrome emblem"></div>'
        '<div class="hero-copy">'
        f'<div class="hero-eyebrow">{esc(SITE["eyebrow"])}</div>'
        f'<h1 class="hero-title">{esc(SITE["name"])}</h1>'
        f'<div class="hero-sub">{esc(SITE["tagline"])}</div>'
        f'<p>{esc(SITE["description"])}</p>'
        '<div class="hero-stats">'
        + chip(len(posts), "Dispatches")
        + chip(len(topics), "Topics")
        + chip(sum(len(p.tags) for p in posts), "Tags")
        + chip(len({p.source_label for p in posts}), "Sources")
        + "</div></div></section>"
    )

    ticker_items = [
        f'<span><b>{len(posts):02d}</b> DISPATCHES</span>',
        f'<span><b>{len(topics):02d}</b> TOPICS</span>',
        '<span><b>ONLINE</b> SYSTEM</span>',
        '<span><b>CHROME DREAMS</b> EDITION</span>',
    ]
    if latest:
        ticker_items.append(f'<span><b>{esc(human_date(latest.date).upper())}</b> LATEST</span>')
    ticker = '<div class="ticker">' + "<i>✦</i>".join(ticker_items) + "</div>"

    latest_cards = "".join(
        post_card(p, "index.html", i) for i, p in enumerate(posts[:6], 1)
    )
    latest_body = (
        f'<div class="cards-grid post-grid">{latest_cards}</div>'
        if latest_cards
        else '<div class="panel-double home-panel"><p class="empty">No dispatches published yet — new writing will appear here.</p></div>'
    )
    latest_html = (
        "<section id=\"latest\">"
        + section_head("01", "Latest Dispatches", f"{len(posts):02d}", "Newest field notes")
        + latest_body
        + "</section>"
    )

    mods = []
    for i, (tslug, tposts) in enumerate(topic_rows, 1):
        label = vuln_label(tposts[0].vuln)
        href = esc(rel_href("index.html", f"archive.html?topic={tslug}"))
        mods.append(
            f'<a class="mod" href="{href}">'
            f'<div class="mod-top"><span class="mod-num">{i:02d}</span><span class="mod-cnt">{len(tposts)} {("post" if len(tposts) == 1 else "posts")}</span></div>'
            f"<h3>{esc(label)}</h3><p>Dispatches tagged {esc(label.lower())} — payloads, bypasses and notes.</p></a>"
        )
    topics_body = (
        '<div class="mod-grid">' + "".join(mods) + "</div>"
        if mods
        else '<p class="empty">No topics yet — topics appear as posts are published.</p>'
    )
    bento = (
        '<section class="bento" id="topics" aria-label="Topics">'
        '<aside class="splash-card">'
        f'<img src="{splash_src}" alt="Iridescent purple character with chrome cross">'
        '<div class="splash-vert">IRIDESCENT DROP — 001 / CURSED CHROME</div>'
        '<div class="splash-cap"><b>Chrome Dreams</b><span>Personal Archive — Y2K</span></div>'
        "</aside>"
        '<div class="modules">'
        + section_head("02", "Topics", f"{len(topic_rows):02d}", "Browse by topic")
        + topics_body
        + "</div></section>"
    )

    archive_cta = (
        '<section>'
        + section_head("03", "All Dispatches", f"{len(posts):02d}", "Search & filter")
        + '<div class="panel-double archive-cta">'
        + '<p class="archive-cta-text">Every dispatch in one place, searchable by keyword, topic, or tag.</p>'
        + f'<a class="source-link" href="{esc(rel_href("index.html", "archive.html"))}">open archive →</a>'
        + "</div></section>"
    )

    content = hero + ticker + latest_html + bento + archive_cta
    return page_shell("index.html", "home", "Home", content, posts)


def build_archive(posts: list[Post]) -> str:
    topics: dict[str, int] = {}
    for p in posts:
        topics[p.topic_slug] = topics.get(p.topic_slug, 0) + 1
    topic_rows = sorted(topics.items(), key=lambda kv: (-kv[1], kv[0]))

    updated_part = f' · updated {esc(human_date(posts[0].date))}' if posts else ''
    header = (
        '<header class="page-header">'
        '<div class="kicker"><span class="dot-green" aria-hidden="true"></span>INDEX // ALL DISPATCHES</div>'
        '<h1 class="page-title">Archive</h1>'
        f'<p class="page-totals">{len(posts)} dispatches · {len(topics)} topics{updated_part} · '
        f'<a class="inline-link" href="{esc(rel_href("archive.html", "index.html"))}">back to home</a></p>'
        "</header>"
    )

    chips = ['<button class="filter-chip active" type="button" data-filter="all">All</button>']
    for tslug, count in topic_rows:
        chips.append(
            f'<button class="filter-chip" type="button" data-filter="{esc(tslug)}">{esc(vuln_label(tslug))} <span class="chip-count">{count}</span></button>'
        )
    cards = "".join(post_card(p, "archive.html", i) for i, p in enumerate(posts, 1))
    empty_hidden = ' style="display:none"' if cards else ""

    content = (
        '<section class="archive-section">'
        '<div class="toolbar">'
        '<input id="search-input" class="filter-input" type="search" placeholder="Search dispatches, payloads, tags…" aria-label="Search dispatches">'
        "</div>"
        f'<div class="chips" id="topic-chips">{"".join(chips)}</div>'
        f'<div class="cards-grid post-grid" id="post-grid">{cards}</div>'
        f'<p class="empty" id="empty-state"{empty_hidden}>{"No dispatches match that filter." if cards else "No dispatches published yet."}</p>'
        "</section>"
    )

    script = r"""<script>
(function () {
  var input = document.getElementById('search-input');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.filter-chip'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('.post-card'));
  var empty = document.getElementById('empty-state');
  var active = 'all';

  function readHash() {
    var params = new URLSearchParams(window.location.search);
    var topic = (params.get('topic') || '').toLowerCase();
    if (topic) active = topic;
  }
  function apply() {
    var q = input && input.value ? input.value.toLowerCase().trim() : '';
    var shown = 0;
    cards.forEach(function (card) {
      var topic = card.getAttribute('data-topic') || '';
      var hay = (card.getAttribute('data-search') || '').toLowerCase();
      var tagOk = active === 'all' || topic === active;
      var queryOk = !q || hay.indexOf(q) !== -1;
      card.style.display = tagOk && queryOk ? '' : 'none';
      if (tagOk && queryOk) shown += 1;
    });
    chips.forEach(function (c) {
      c.classList.toggle('active', (c.getAttribute('data-filter') || 'all') === active);
    });
    if (empty) empty.style.display = shown ? 'none' : 'block';
  }

  readHash();
  apply();
  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      active = chip.getAttribute('data-filter') || 'all';
      apply();
      if (window.history && window.history.replaceState) {
        var url = active === 'all' ? 'archive.html' : 'archive.html?topic=' + encodeURIComponent(active);
        window.history.replaceState(null, '', url);
      }
    });
  });
  if (input) input.addEventListener('input', apply);
})();
</script>"""
    # patch relative archive URL in script for pages in root (archive.html lives in root).
    return page_shell("archive.html", "archive", "Archive", header + content + script, posts, header_html="")


def build_post(post: Post, posts: list[Post]) -> str:
    page_rel = post.href
    header = (
        '<header class="page-header">'
        f'<div class="kicker"><span class="dot-green" aria-hidden="true"></span>DISPATCH // {esc(post.topic_label.upper())}</div>'
        f'<h1 class="page-title">{esc(post.title)}</h1>'
        f'<p class="page-totals">{esc(human_date(post.date))} · {esc(post.topic_label)} · {post.read_min} min read · '
        f'<a class="inline-link" href="{esc(rel_href(page_rel, "index.html"))}">back to home</a></p>'
        "</header>"
    )

    toc_html = ""
    if post.headings:
        links = "".join(
            f'<a href="#{esc(hid)}">{esc(strip_markdown(text))}</a>'
            for level, text, hid in post.headings
            if level <= 3
        )
        if links:
            toc_html = (
                '<div class="panel-kicker">ON THIS PAGE</div>'
                f'<nav class="reading-nav" aria-label="Post sections">{links}</nav>'
                '<div class="rail-divider"></div>'
            )

    tags_dd = ", ".join(f"#{slugify(t)}" for t in post.tags) or "—"
    source_dd = (
        f'<a class="inline-link" href="{esc(post.source_url)}" target="_blank" rel="noopener noreferrer">{esc(post.source_label)} ↗</a>'
        if post.source_url
        else esc(post.source_label or "—")
    )
    idx = posts.index(post)
    prev_post = posts[idx + 1] if idx + 1 < len(posts) else None
    next_post = posts[idx - 1] if idx > 0 else None
    pager = []
    if next_post:
        pager.append(
            f'<a class="pager-link" href="{esc(rel_href(page_rel, next_post.href))}"><span>← newer</span><b>{esc(next_post.title)}</b></a>'
        )
    if prev_post:
        pager.append(
            f'<a class="pager-link" href="{esc(rel_href(page_rel, prev_post.href))}"><span>older →</span><b>{esc(prev_post.title)}</b></a>'
        )
    pager_html = f'<div class="pager">{"".join(pager)}</div>' if pager else ""

    rail = (
        '<aside class="panel-double reading-rail">'
        + toc_html
        + '<div class="panel-kicker">DISPATCH DETAILS</div>'
        + '<dl class="meta-list">'
        + f'<div class="meta-row"><dt>Date</dt><dd>{esc(human_date(post.date))}</dd></div>'
        + f'<div class="meta-row"><dt>Topic</dt><dd>{esc(post.topic_label)}</dd></div>'
        + f'<div class="meta-row"><dt>Tags</dt><dd>{esc(tags_dd)}</dd></div>'
        + f'<div class="meta-row"><dt>Source</dt><dd>{source_dd}</dd></div>'
        + f'<div class="meta-row"><dt>Length</dt><dd>{post.words} words · {post.read_min} min</dd></div>'
        + "</dl>"
        + '<div class="rail-divider"></div>'
        + f'<a class="inline-link" href="{esc(rel_href(page_rel, "archive.html"))}">back to archive</a>'
        + "</aside>"
    )

    related = [p for p in posts if p.slug != post.slug and p.topic_slug == post.topic_slug][:3]
    related_html = ""
    if related:
        related_html = (
            '<section class="related-section">'
            + section_head("✧", "Related dispatches", f"{len(related):02d}", f"More in {post.topic_label}")
            + '<div class="cards-grid post-grid">'
            + "".join(post_card(p, page_rel) for p in related)
            + "</div></section>"
        )

    content = (
        '<div class="reading-layout">'
        + rail
        + '<div class="reading-main">'
        + '<article class="panel-double note-panel post-panel">'
        + '<div class="hunt-content">'
        + post.body_html
        + "</div></article>"
        + pager_html
        + "</div></div>"
        + related_html
    )
    return page_shell(page_rel, "post", post.title, content, posts, header_html=header)


def build_about(posts: list[Post]) -> str:
    cross_src = esc(rel_href("about.html", "assets/chrome/diamond-cross.jpg"))
    emblem_src = esc(rel_href("about.html", "assets/chrome/emblem.jpg"))
    header = (
        '<header class="page-header">'
        '<div class="kicker"><span class="dot-green" aria-hidden="true"></span>ABOUT // THE ARCHIVE</div>'
        '<h1 class="page-title">About</h1>'
        f'<p class="page-totals">{len(posts)} dispatches · Chrome Dreams edition · '
        f'<a class="inline-link" href="{esc(rel_href("about.html", "index.html"))}">back to home</a></p>'
        "</header>"
    )
    content = (
        '<div class="reading-layout">'
        '<aside class="panel-double reading-rail about-rail">'
        f'<div class="about-art"><img src="{emblem_src}" alt="Chrome emblem"></div>'
        '<div class="panel-kicker">SIGNAL</div>'
        '<p class="about-rail-text">A personal blog for notes, experiments, and things learned along the way.</p>'
        '<div class="rail-divider"></div>'
        f'<a class="inline-link" href="{esc(rel_href("about.html", "archive.html"))}">browse the archive</a>'
        "</aside>"
        '<div class="reading-main">'
        '<section class="panel-double about-panel">'
        '<div class="panel-kicker">WHAT THIS IS</div>'
        f'<h2 class="about-heading">Field notes, kept clean.</h2>'
        f'<div class="hunt-content"><p>{esc(SITE["description"])}</p>'
        '<p>Nothing is published here yet. New entries will appear as they are written — notes, experiments, and things worth remembering.</p>'
        '<p>No targets, secrets, or private data are published here.</p></div>'
        "</section>"
        '<section class="panel-double about-panel">'
        '<div class="panel-kicker">COLOPHON</div>'
        '<dl class="meta-list about-meta">'
        '<div class="meta-row"><dt>Content</dt><dd>Markdown files in <code class="inline-code">posts/</code></dd></div>'
        '<div class="meta-row"><dt>Generator</dt><dd><code class="inline-code">build.py</code> — Python standard library only</dd></div>'
        '<div class="meta-row"><dt>Hosting</dt><dd>GitHub Pages, static HTML</dd></div>'
        '<div class="meta-row"><dt>Theme</dt><dd>Chrome Dreams — Y2K neon chrome</dd></div>'
        "</dl>"
        "</section>"
        f'<section class="panel-double about-panel about-art-panel">'
        f'<img src="{cross_src}" alt="Chrome cross">'
        '<div><div class="panel-kicker">WRITING A NEW POST</div>'
        '<div class="hunt-content"><p>Add a Markdown file under <code class="inline-code">posts/</code> with <code class="inline-code">title</code>, <code class="inline-code">date</code>, <code class="inline-code">vuln</code>, <code class="inline-code">tags</code>, and <code class="inline-code">source</code> frontmatter, then run <code class="inline-code">python3 build.py</code> and push.</p></div></div>'
        "</section>"
        "</div></div>"
    )
    return page_shell("about.html", "about", "About", header + content, posts)


def build_feed(posts: list[Post]) -> str:
    base = SITE.get("url", "").rstrip("/")
    items = []
    for p in posts:
        link = f"{base}/{p.href}" if base else p.href
        pub = ""
        try:
            dt = datetime.strptime(p.date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            pub = dt.strftime("%a, %d %b %Y 00:00:00 +0000")
        except Exception:
            pass
        items.append(
            "<item>"
            f"<title>{esc(p.title)}</title>"
            f"<link>{esc(link)}</link>"
            f"<guid isPermaLink=\"false\">{esc(link)}</guid>"
            f"<pubDate>{esc(pub)}</pubDate>"
            f"<category>{esc(p.topic_label)}</category>"
            f"<description>{esc(p.excerpt)}</description>"
            "</item>"
        )
    home = f"{base}/index.html" if base else "index.html"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        f"<title>{esc(SITE['name'])} — {esc(SITE['sub'])}</title>"
        f"<link>{esc(home)}</link>"
        f"<description>{esc(SITE['description'])}</description>"
        + "".join(items)
        + "</channel></rss>\n"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    if not POSTS_DIR.exists():
        print("error: posts/ directory not found", file=sys.stderr)
        return 1
    posts = load_posts()

    written = 0
    (ROOT / "index.html").write_text(build_index(posts), encoding="utf-8")
    written += 1
    (ROOT / "archive.html").write_text(build_archive(posts), encoding="utf-8")
    written += 1
    (ROOT / "about.html").write_text(build_about(posts), encoding="utf-8")
    written += 1

    posts_out = ROOT / "posts"
    posts_out.mkdir(exist_ok=True)
    for post in posts:
        (ROOT / post.href).write_text(build_post(post, posts), encoding="utf-8")
        written += 1

    (ROOT / "feed.xml").write_text(build_feed(posts), encoding="utf-8")
    written += 1

    topics = len({p.topic_slug for p in posts})
    print(f"built {written} files · {len(posts)} posts · {topics} topics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
