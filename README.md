# H2 — hamid reza anami

Personal site of **Hamid Reza Anami (H2)** — security research, CTF writeups, and a little bit of grass. Minimal pure-black theme, zero frameworks, static HTML generated with the Python standard library.

Small extras: flip-text route links with underline draw, logo fire particles that linger after hover, smooth page transitions, article reading progress + copy-code buttons, a pixel-art Dog on `/grass` (click for hearts, a random bark, and proof of Dog), social icon tooltips, a custom 404 page, and two secrets: type `h2` anywhere or click the X icon twice.

Live at: https://cageuser01-svg.github.io/h2blog/

## Routes

```
/                     home
/blog/                security research articles  (posts/*.md)
/ctf-writeups/        CTF writeups                 (ctf-writeups/*.md)
/grass/               personal page (with Dog)
/blog/<slug>/         an article
/ctf-writeups/<slug>/ a CTF writeup
```

The site ships empty on purpose — add your own posts under `posts/` and `ctf-writeups/`.

## Structure

```
blog/
  build.py            # zero-dependency Python generator (stdlib only)
  theme.css           # pure black & white theme
  posts/              # Markdown posts for /blog/
  ctf-writeups/       # Markdown posts for /ctf-writeups/
  assets/
    fonts/            # self-hosted Inter variable fonts
    logos/            # GitHub / X / Gmail SVG icons
    vendor/           # highlight.js (code highlighting)
    site.js           # page transitions, dog click effects, copy buttons, easter eggs
    favicon.svg
  index.html          # generated: home
  blog/index.html     # generated: /blog/ listing
  ctf-writeups/       # generated: /ctf-writeups/ listing + post pages
  grass/index.html    # generated: /grass/
  404.html            # generated: custom not-found page
  feed.xml            # generated: RSS feed
  .nojekyll           # tells GitHub Pages to serve files as-is
```

Generated HTML is committed so GitHub Pages can serve directly from the `main` branch root. **Do not hand-edit the generated HTML** — edit Markdown files or `build.py` and rebuild.

## Writing a post

Create `posts/my-post.md` (or `ctf-writeups/my-challenge.md`):

````markdown
---
title: "My post title"
date: 2026-12-30
description: "Optional one-line summary for SEO and RSS."
tags: [xss, ctf]
---

Your Markdown content here. Headings, **bold**, *italic*, links, inline
`code`, fenced code blocks, lists, blockquotes and images are supported.

```python
print("syntax highlighted")
```

![alt text](https://example.com/image.png)

![alt text](https://example.com/gif.gif "Caption shown under the image")
````

- The post URL comes from the filename (`my-post.md` → `/blog/my-post/`).
- Frontmatter is optional; the first `# Heading` is stripped when it duplicates the title.
- Put an optional caption as the image title (`"..."`) to render it as a centered figure with a caption. GIFs are constrained to a smaller width, like the reference.
- Code blocks get syntax highlighting via bundled highlight.js.

## Building

```bash
python3 build.py
```

This regenerates `index.html`, `grass/index.html`, `blog/`, `ctf-writeups/`, all post pages and `feed.xml`.

To change the site name, links or email, edit the `SITE` dict at the top of `build.py`. To change the look, edit `theme.css` (variables live in `:root`). The `/grass` text lives in `build_grass()` in `build.py`, and the dog artwork/animation is `DOG_SVG` plus the `.dog-*` rules in `theme.css`.

## Publishing

```bash
git add -A
git commit -m "New post: ..."
git push
```

GitHub Pages is configured to deploy from the `main` branch root (`/`). Pushing updates the live site automatically.
