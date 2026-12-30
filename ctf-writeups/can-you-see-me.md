---
title: "Can You See Me?: bypassing an admin OTP with __proto__"
date: 2026-12-31
source: "https://pwnbox.io/challenges/can-you-see-me"
description: "A PwnBox broken-authentication lab where the admin OTP lookup used a plain JavaScript object, so submitting the inherited __proto__ property skipped the four-digit code entirely."
tags: [auth, otp, prototype, ctf, pwnbox]
---

Can You See Me? was a PwnBox authentication and recon lab: a small social network called **Breeze** where users share posts and report each other. The goal was to reach the supervisor's `/admin/panel` and recover the flag. The hint pointed straight at the gate: bypass the OTP.

**Result:** `/login` leaked the `normal_user` credentials in an HTML comment, and `/api/users/search?q=` listed all users, including `supervisor`. The admin portal only asked for the supervisor username, then issued a four-digit OTP. A full `0000`–`9999` brute-force sweep on one pending session failed, but a `500` stack trace showed the handler ran `String(req.body.otp)`. Submitting `otp=__proto__` on a pending supervisor session redirected straight to `/admin/panel` and returned the flag `pwnbox{<redacted>}`. The OTP lookup was a plain JavaScript object, so inherited `Object.prototype` properties passed the truthiness/existence check.

## Mapping Breeze and the admin portal

`GET /login` returned a clean sign-in page with a source comment left in production:

```html
<!-- default credentials: username: normal_user | password: qwerty -->
```

Logging in as `normal_user` / `qwerty` returned `302 /feed` and an `HttpOnly` `connect.sid` session cookie. The feed was server-rendered HTML with eight posts and an inline script that called two endpoints:

- `GET /api/users/search?q=<query>` — user search for the report dialog;
- `POST /report` — report a post with `{ postId, reportedUser, reason }`.

The search endpoint did not require authentication. An empty query returned all 11 users, including two accounts that had no posts:

```json
[
  { "username": "supervisor", "displayName": "System Supervisor" },
  { "username": "normal_user", "displayName": "Normal User" },
  "...",
  { "username": "iris_tang", "displayName": "Iris Tang" }
]
```

`GET /robots.txt` ended with `User-agent: * / Disallow: /admin`, revealing the unlinked admin area. `OPTIONS` route enumeration mapped the complete flow:

- `GET /admin` — admin username form;
- `POST /admin/login` — accepts a username;
- `GET /admin/otp` — OTP entry form;
- `POST /admin/verify` — verifies the OTP;
- `GET /admin/panel` — protected admin panel with the flag.

Submitting `username=supervisor` to `/admin/login` returned `302 /admin/otp` and set up a pending supervisor session. Other usernames returned the same form with `Access restricted. Authorised personnel only.`

## The OTP gate

`GET /admin/otp` rendered a form with a single `otp` field capped at four digits, with client-side filtering to digits only and a note that the code was dispatched to the registered supervisor channel. The page was identical across sessions and contained no code, hidden field, or token leak.

A few probes established how `/admin/verify` worked:

- A fresh session posting to `/admin/verify` redirected to `/admin`.
- A pending session with a wrong code returned `200` with `Invalid or expired OTP.`
- Malformed `otp[toString]=x` returned a `500` stack trace:

```text
TypeError: Cannot convert object to primitive value
    at /app/app.js:230:27
```

That line showed the handler called `String(req.body.otp)` before checking it. A malformed search query (`/api/users/search?q[toString]=x`) similarly leaked `/app/app.js:193:29` inside `String.includes`, confirming the app is a small Express server with in-memory data.

Since the UI advertised a four-digit numeric code and there was no visible attempt counter or application-level lockout, I ran a paced sweep of all 10,000 padded values (`0000`–`9999`) on a single pending session. Every response was `200 Invalid or expired OTP.` The code was not a static four-digit value.

## The bypass

The `String(req.body.otp)` trace was the clue. If the server stored generated codes in a plain JavaScript object and checked membership by truthiness or `in` — for example `if (otpStore[otp])` — then inherited properties from `Object.prototype` would look like valid entries. `otpStore["__proto__"]` resolves to `Object.prototype`, which is truthy.

With a pending supervisor session (`POST /admin/login username=supervisor` followed by `GET /admin/otp`), I submitted:

```http
POST /admin/verify HTTP/1.1
Host: <instance>.pwnbox-lab.com
Content-Type: application/x-www-form-urlencoded
Cookie: connect.sid=<pending-supervisor-session>

otp=__proto__
```

The response was `302 /admin/panel`. Requesting `/admin/panel` with the same cookie returned `200`:

```html
<div class="flag-text">pwnbox{<redacted>}</div>
```

Fresh pending sessions also accepted `constructor`, `toString`, `valueOf`, and `hasOwnProperty` as OTP values, each returning `302 /admin/panel`. Every tested inherited property on `Object.prototype` passed the check.

## Why it worked

The OTP verification treated the submitted code as a key on a plain JavaScript object:

```javascript
const otpStore = {}; // generated codes / validated OTPs
// ...
if (otpStore[String(req.body.otp)]) {
  // treat as verified
}
```

Plain objects inherit from `Object.prototype`. Looking up any inherited property name returns a truthy value instead of `undefined`:

- `otpStore["__proto__"] === Object.prototype` → truthy;
- `"__proto__" in otpStore` → `true`;
- `otpStore["constructor"]` → `Object` (truthy);
- `otpStore["toString"]`, `valueOf`, `hasOwnProperty` → inherited functions (truthy).

Because the check only tested whether the lookup was truthy (or whether the key existed via `in`), it never compared the submitted value against the real generated four-digit code. Sending an object (`otp[toString]=x`) made `String(req.body.otp)` throw before the lookup, which produced the `500` that pointed at the coercion step.

## Impact

An unauthenticated attacker can enumerate users through the public search endpoint, find the hidden `supervisor` account and the `/admin` portal through `robots.txt`, open a pending supervisor session with only the username, and bypass the OTP gate entirely by submitting `otp=__proto__`. Access to `/admin/panel` exposes the challenge flag; in a real application the same check would grant supervisor access without ever receiving the out-of-band code.

## Root cause

The OTP verification handler used attacker-controlled input as a dynamic property key on a plain object and checked validity by truthiness or property existence. It did not validate that the OTP was a four-digit numeric string before the lookup, and it did not use an own-property check or a prototype-free map. As a result, inherited `Object.prototype` properties were treated as valid OTP entries.

## Remediation

- Validate the OTP as a strict four-digit string (`/^\d{4}$/`) before any lookup and reject non-string/object inputs.
- Store OTPs in a `Map` or an `Object.create(null)` dictionary, and use `Object.hasOwn(store, otp)` before reading.
- Compare the submitted code against the exact server-generated code (constant-time), bound to the pending session and account, with single-use consumption, short expiry, and rate limiting.
- Avoid exposing default credentials in HTML comments, and restrict user-directory endpoints to authenticated, authorized callers.

## Conclusion

Breeze's admin portal protected the panel with a username-only first step and a four-digit OTP. The whole numeric keyspace was rejected, but the OTP check used a plain object lookup, so the inherited property name `__proto__` resolved to the truthy `Object.prototype` and passed validation. One form field later, `/admin/panel` handed over the flag.

```text
GET /login → comment: normal_user / qwerty
GET /api/users/search?q= → supervisor (System Supervisor)
GET /robots.txt → Disallow: /admin
POST /admin/login username=supervisor → 302 /admin/otp
GET /admin/otp → 4-digit OTP form (pending session)
POST /admin/verify otp=__proto__
  └─ otpStore["__proto__"] → Object.prototype (truthy) → 302 /admin/panel
GET /admin/panel → pwnbox{<redacted>}
```
