---
title: "We Need to Talk About CSRF Again"
date: 2026-12-29
source: "https://blog.voorivex.team/we-need-to-talk-about-csrf-again"
vuln: csrf
tags: [csrf, content-type, fastapi, chromium, apollo, graphql, xs-leak, apq]
---

# CSRF after content-type defenses: missing header, extra safelist, Apollo XS-Leak

Assumes cross-site cookies (`SameSite=None; Secure`); server returns JSON; response unreadable cross-origin.
FastAPI (pre-patch) parsed JSON when `Content-Type` was absent (`if not content_type_value: json_body = await request.json()`). Untyped `Blob` sends no Content-Type -> simple request, no preflight:
```javascript
fetch('https://target.example/profile/edit', {
  method: "POST",
  body: new Blob([JSON.stringify({ name: "pwn", email: "attacker@example.test" })]),
  credentials: "include",
});
```
Chromium CORS safelist had a fourth simple type `message/ad-auction-trusted-signals-request` behind default-on `kProtectedAudienceCorsSafelistKVv2Signals` (patched). JSON body with this header skips preflight; `express.json({type:()=>true})` parses it; blocklists naming only the 3 RFC types + empty string miss it:
```javascript
fetch("https://target.example/profile", {method:"POST", headers:{"Content-Type":"message/ad-auction-trusted-signals-request"}, body:JSON.stringify({name:"pwned"}), credentials:"include"});
```
Apollo Server `preventCsrf` blocklists only 3 non-preflighted types; GET queries pass with ads Content-Type (mutations blocked on GET; `bodyParser.json()` requires strict `application/json` on POST). Prime 36 huge alias queries via APQ hashes server-to-server; victim GET `?extensions={"persistedQuery":{"version":1,"sha256Hash":"..."}}`; response-size timing (`performance.getEntriesByName(url).pop().duration`) leaks secret char-by-char.