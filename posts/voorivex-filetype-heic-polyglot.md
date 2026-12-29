---
title: "The Usual Suspect: Type Confusion in Twelve Bytes"
date: 2026-12-29
source: "https://blog.voorivex.team/usual-suspect-type-confusion-in-twelve-bytes"
vuln: file-upload
tags: [file-upload, polyglot, file-type, heic, image, content-type, type-confusion]
---

# Type confusion in twelve bytes: HEIC/JS/HTML/JSON polyglot

Precondition: Node upload gate calls `file-type` (`fromBuffer`) and download serves `Content-Type` from attacker-chosen filename extension.
`file-type` HEIC detection checks `ftyp` at offset 4, byte 8 `& 0x60 != 0`, and brand bytes 8-11 (`heic`, `heix`, `mif1`, `avif`); it never reads box-size bytes 0-3.
Overwrite bytes 0-3 with target-grammar opener: `/*` for JS/CSS comment, `<!--` for HTML comment, `"` + filler for JSON string; keep bytes 4-11 valid and append payload.
Generator head: `b"/*--" + b"ftyp" + b"heic" + b"\x00\x00\x00\x00" + b"heicmif1"` then close with `b"*/\n"` + payload.
Proof: `file-type.fromBuffer` returns `{ext:'heic', mime:'image/heic'}` while `node --check poly.heic.js` passes.
Three-checkpoint mismatch: presigned upload policy checks declared `image/*`; server sniff says `image/heic`; download derives `Content-Type` from filename extension (`.js`, `.html`, `.json`, `.css`, `.svg`).
Same bytes served under chosen extension become stored XSS/script/JSON; `.js` can target a service worker. Fix re-encode uploaded images, persist byte-verified MIME, serve exactly that MIME with `nosniff`, never trust attacker extension.