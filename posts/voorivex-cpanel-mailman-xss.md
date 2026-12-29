---
title: "Two cPanel Zero Day Vulnerabilities"
date: 2026-12-29
source: "https://blog.voorivex.team/two-cpanel-zero-day-vulnerabilities"
vuln: xss
tags: [xss, cpanel, mailman, json-dumps, script-context, stored-xss, csp]
---

# cPanel Mailman fork pre-auth reflected and stored XSS

cPanel & WHM 11.134.0.13 bundles Mailman 2.2.0.42 fork; `/mailman/` CGI pages reachable pre-auth, old Python string-built HTML.
Reflected XSS on every Mailman page: `mpidentity` query param reflected into inline `<script>` via `json.dumps(pageData)`; `json.dumps` escapes quotes but not `/`, so `</script>` breaks out:
```text
http://target/mailman/listinfo?mpidentity=%3C/script%3E%3Csvg/onload=alert(document.domain)%3E
```
Second source: `cleansedPathInfo()` injects URL path section into same serialized JSON (`"section": "</script><img src=x onerror=...>"`).
Stored XSS in moderator queue: send non-member email held for moderation whose `From` header contains HTML; `admindb.py` `show_post_requests()` escapes headers blob and subject with `Utils.websafe()` but renders `sender` raw on one line:
```text
From: "<script>alert(document.cookie)</script>"@attacker.example
```
Moderator opens `GET /mailman/admindb/<list>?msgid=<n>` -> script runs in authenticated session; admin cookie `HttpOnly`, so impact is actions with moderator privileges.
Detection: fingerprint `gnu-head-tiny`/`mailman`; harmless sentinel `mpidentity=randomtest` avoids WAF stripping real payload.