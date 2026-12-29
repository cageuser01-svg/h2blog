# Never More — Security Research Blog

A static blog in the **Chrome Dreams** (Y2K neon chrome) style. Markdown in, static HTML out, hosted on GitHub Pages.

Live at: https://cageuser01-svg.github.io/h2blog/

The blog ships empty on purpose — no reports or writeups are included. Add your own posts under `posts/`.

## Structure

```
blog/
  build.py          # zero-dependency Python generator (stdlib only)
  theme.css         # Chrome Dreams theme
  posts/            # Markdown posts (one file per dispatch)
  assets/chrome/    # emblem / splash / cross art
  index.html        # generated: home
  archive.html      # generated: searchable archive + topic filters
  about.html        # generated: about page
  posts/<slug>.html # generated: individual posts
  feed.xml          # generated: RSS feed
  .nojekyll         # tells GitHub Pages to serve files as-is
```

Generated files are committed so GitHub Pages can serve them directly from the `main` branch root. **Do not hand-edit the generated HTML** — edit `posts/*.md` or `build.py` and rebuild.

## Writing a new post

Create `posts/my-new-post.md`:

```markdown
---
title: "My new post title"
date: 2026-12-30
source: "https://example.com/original-writeup"
vuln: xss
tags: [xss, dom, sanitizer]
---

Your Markdown content here. Code fences, inline code, lists, quotes,
and links are supported (and escaped safely).
```

- `vuln` sets the topic pill and the archive topic filter. Add a friendly label in `VULN_LABELS` in `build.py` if it's a new class.
- `tags` are optional; the topic is always added as a tag.
- The post slug comes from the filename.
- The first `# Heading` is stripped if present, since the title is rendered from frontmatter.

## Building

```bash
python3 build.py
```

This regenerates `index.html`, `archive.html`, `about.html`, all `posts/*.html`, and `feed.xml`. Preview locally by opening `index.html` in a browser.

To change the blog name, tagline, or description, edit the `SITE` dict at the top of `build.py`, then rebuild.

To change the look, edit `theme.css` (CSS variables live in `:root`).

## Publishing

```bash
git add -A
git commit -m "New post: ..."
git push
```

GitHub Pages is configured to deploy from the `main` branch root (`/`). Pushing updates the live site automatically. Set `SITE["url"]` in `build.py` to your Pages URL to make RSS links absolute.
