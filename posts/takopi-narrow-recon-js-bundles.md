---
title: "Narrow Recon checklist — Phase 05: JS bundles, chunk maps and source maps"
date: 2026-12-29
source: "https://takopi.thezodd.com/checklist/narrow-recon.html#p5"
vuln: recon
tags: [narrow-recon, js-bundles, chunk-map, sourcemap, recon, checklist]
---

# Narrow Recon checklist — Phase 05: JS bundles, chunk maps and source maps

- Build the complete script list from the network log, including cross-origin tag managers, SDKs and inline IIFE loaders, then save each body to a bundles folder. Same-origin `<script src>` parsing misses tag-manager style loaders, whose route guards can be the only signal for a sub-app.
- Never analyze a bundle from proxy-captured bodies, `curl` it to disk first: proxies and browser recorders can truncate large bodies, leaving a captured bundle incomplete.
- Once files are on disk an AI assistant can help: one bundle at a time, ask for every endpoint, parameter, hidden route and secret, then confirm each one in the file yourself before use.
- Read the whole chunk-map expression, not just the object (`r.u = e => (76 === e ? "common": e) + "." + {...}[e] + ".js"`), then fetch every chunk it names.
- Prefixes, suffixes (`-es2015`) and renamed ids change the real file name; union HTML script tags with the map because entry chunks never appear in `.u=`, and an admin chunk exists on the server whether or not you can open the admin page.
- The runtime can be inlined in the HTML: extract inline scripts before concluding "no lazy chunks", and write "no chunk map" down in those words.
- Request `<bundle>.js.map` for every bundle, read the tail of each bundle for `sourceMappingURL`, and probe even when nothing points at one.
- The comment can name a different file, `hidden` maps omit it, a blind probe can `301` to a gated source host (a third outcome beside "none" and "served"), and control with a map whose `.js` sibling does not exist: the same answer means nothing was looked up.
- Unpack `sourcesContent` into a source folder and grep the real source; for minified-only bundles try the unminified sibling (drop `.min`). A served `.js.map` is never a finding by itself; extract endpoints, hosts and secrets and record them in notes.
- Grep URL templates and keep placeholders (template-literal fetch and axios calls, `"/a/" + v + "/b"`, `.concat()` chains), plus declarative API tables (`name: {path, method, contentType}`):

```bash
grep -oP 'fetch\(`[^`]+`' bundle.js | sed 's/\${[a-zA-Z_][a-zA-Z0-9_]*}/{slug}/g'
```

- A declarative table gives every endpoint, verb and content type but no parameter names; get those from form-definition objects (`isRequired`, validation regex tables).
- Extract request-body schemas: the object passed to `JSON.stringify` is the schema; record every field with its nesting depth next to its endpoint.
- The field that never appears in traffic is tested first: diff the JS-derived field set against crawl wire traffic and keep the difference as the priority list.
- Grep for mode switches, flags and client-only routes: `URLSearchParams(location.search).get(`, `searchParams.get(`, `isAdmin`, `featureFlag`, router `path:` entries and role strings.
- A mode parameter (`embedded`, `debug`, `theme`, `env`) can lazy-load a postMessage bridge chunk; load the page with each and diff the chunks fetched. A bundled default of `off` or `0` on a security gate fails open.