---
title: "Content-Type Override to Stored XSS on Public Objects"
date: 2026-12-29
source: "https://blog.voorivex.team/content-type-override-to-stored-xss-on-public-objects"
vuln: xss
tags: [xss, stored-xss, content-type, minio, s3, cloud-storage, presigned-url]
---

# Content-Type override to stored XSS on public objects

Precondition: publicly readable uploaded object served from the target's own origin (`cdn.target.example` or `target.example/uploads/`); upload forced `image/png`.
MinIO: append `?response-content-type=text/html` to anonymous GET; MinIO whitelists `response-*` params and overwrites stored headers after setting object metadata, with no auth check:
```http
GET /uploads/avatar123.png?response-content-type=text/html HTTP/1.1
Host: cdn.target.example
```
Response: `200 OK`, `Content-Type: text/html` on the same bytes -> stored XSS on target origin if payload contains HTML/JS.
S3: same anonymous parameter returns `400 InvalidRequest`: `Request specific response headers cannot be used for anonymous GET requests.`
If the object is publicly readable, sign a presigned GET URL with your own AWS credentials (`ResponseContentType=text/html` in `generate_presigned_url`); S3 honors the override.
Unknown bucket/region: send a deliberately mis-signed request; `SignatureDoesNotMatch` includes `<CanonicalRequest>` with the real `host:<bucket>.s3.<region>.amazonaws.com`.
Test every public upload URL for `response-content-type=text/html`; impact depends on the asset being served same-origin.