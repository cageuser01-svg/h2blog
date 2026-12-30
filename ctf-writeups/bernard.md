---
title: "Bernard: taking over Gourmet Delights with a predictable password-reset token"
date: 2026-12-30
source: "https://pwnbox.io/challenges/bernard"
description: "A PwnBox authentication lab where the password-reset token was SHA-256(user_id + epoch_ms), using a public user ID and the current millisecond as its only unknown input."
tags: [auth, password-reset, predictable-token, ctf, pwnbox]
---

Bernard was a PwnBox authentication lab: a small food blog called **Gourmet Delights** with a public post feed, a login form, a simulated email inbox, and a password-reset flow. The goal was to become the privileged `manager` user and recover the flag from the manager's confidential inbox message.

**Result:** `/api/posts` exposed `manager`'s 64-hex `author_id`, while `/profile` exposed the current user's id in a hidden `#user-id` element. The password-reset token was derived as `SHA-256(user_id + int(time.time() * 1000))`. After verifying that formula with reset emails from the low-privileged `attacker` account, I calibrated the response-time offset, searched candidate milliseconds around a `manager` reset request, reset the password, logged in, and read the flag `pwnbox{<redacted>}` from the manager's confidential email.

## Mapping the blog and auth flow

`GET /` returned the Gourmet Delights homepage. Its inline JavaScript fetched `/api/posts` and rendered 49 posts. The API was unauthenticated and exposed both `author_username` and `author_id` for every post. Post id `1` was authored by `manager` with:

```text
author_username: manager
author_id:       037099bf574b5a570838826e8927bb6221a1647d282b1166cd4cdd330eeae11a
```

The authentication surface was small:

- `GET`/`POST /login`
- `GET`/`POST /forgot-password`
- `GET`/`POST /reset-password/<token>`
- `GET /profile`
- `GET /logout`
- `GET /api/email/<username>` — a simulated email helper

Logging in with the supplied low-privileged `attacker` account returned `302 /` and set an `HttpOnly` Flask `session` cookie. `GET /profile` rendered the current identity and a hidden element with another 64-hex identifier:

```html
<div id="user-id" style="display: none;">6a6c623dc3e553fdf4a33ca4355932fe5f443ada92d74026995cac19469fd6be</div>
```

The `/forgot-password` endpoint also leaked valid usernames. Existing accounts returned a `2547`-byte success page in about 1.8–2.0 seconds, while unknown accounts returned a `2510`-byte `User not found` page in about 0.6–0.7 seconds. That was a useful side channel, though `manager` was already visible in `/api/posts`.

## The password-reset flow

Requesting a reset for `attacker` produced an email readable at `GET /api/email/attacker`. That mailbox was publicly accessible as a helper for the attacker account; other existing users' mailboxes returned `403` unless the session belonged to that username. The email contained:

```text
subject: Password Reset
content: Click the link to reset your password: http://<host>/reset-password/<64-hex-token>
```

`/reset-password/<token>` accepted only the full 64-hex token. A valid token rendered a form containing `password` and `confirm_password`; an invalid or consumed token rendered `Invalid or expired reset token`.

I checked whether the reset handler let me supply a different user alongside the token. Adding `username=manager`, `user_id=<manager_id>`, `email`, or similar fields in the form, query string, or headers still changed only the attacker's password. Token truncation, wildcards, uppercase variants, and SQL-injection payloads returned the invalid-token page. The reset page had no hidden username field.

The signed Flask session cookie decoded to `{"user_id":"6a6c...","username":"attacker"}`. Modified cookies were rejected, and common Flask secrets and dictionary candidates did not reproduce the signature. The token itself became the interesting target.

## Finding the token formula

Password-reset tokens were 64 lowercase hex characters, and both the target's and the attacker's 64-hex user IDs were exposed. A token generated for the attacker did not match hashes of the username or user ID alone, nor common timestamp forms using whole seconds. It did match the user ID concatenated with the epoch timestamp in milliseconds:

```python
token = hashlib.sha256(f"{user_id}{int(time.time() * 1000)}".encode()).hexdigest()
```

For example, a token from an email with timestamp `1798648884` matched:

```python
hashlib.sha256(b"6a6c623dc3e553fdf4a33ca4355932fe5f443ada92d74026995cac19469fd6be1798648884909").hexdigest()
```

Additional attacker tokens matched the same formula. The digest looked strong, but the only unknown input was the exact millisecond used when the token was generated.

## Predicting the manager token

The attacker mailbox gave me a way to measure that millisecond. I recorded the local time when each `/forgot-password` response arrived, then found the exact millisecond timestamp that reproduced the token in the attacker mailbox. Across three sequential requests, the difference between local response receipt and the token's epoch timestamp was `0.318 s`, `0.138 s`, and `0.856 s`; the median was `0.318 s`.

I then sent a reset request for `manager`:

```http
POST /forgot-password HTTP/1.1
Host: bfe38dd66cce.pwnbox-lab.com
Content-Type: application/x-www-form-urlencoded

username=manager
```

The request was sent at local epoch `1798648963.744` and the response arrived at `1798648965.599`. Subtracting the median response offset gave an estimated token millisecond of `1798648965281`.

For each candidate millisecond around that estimate, I computed:

```python
candidate = hashlib.sha256(f"{manager_user_id}{candidate_ms}".encode()).hexdigest()
```

and requested:

```http
GET /reset-password/<candidate> HTTP/1.1
Host: bfe38dd66cce.pwnbox-lab.com
```

A valid token returned the reset form and did not contain `Invalid or expired reset token`. After expanding the search to a ±250 ms window, millisecond `1798648965457` returned the valid form.

## Taking over the manager account

I submitted a new password for the manager account using the recovered token:

```http
POST /reset-password/<manager_token> HTTP/1.1
Host: bfe38dd66cce.pwnbox-lab.com
Content-Type: application/x-www-form-urlencoded

password=<new-password>&confirm_password=<new-password>
```

The response confirmed `Your password has been reset. You can now sign in with your new password.` Logging in as `manager` at `POST /login` returned `302 /` and set a valid session cookie. `GET /profile` now showed `Signed in as manager` and the manager's user ID.

The profile page itself did not contain the flag. `GET /api/email/manager` with the manager session returned the manager's simulated inbox. It contained a confidential message:

```text
subject: CONFIDENTIAL — Master Recovery Key
content: Per board policy, the master recovery key for the Gourmet Delights console is pwnbox{<redacted>}. Do not forward this message.
```

That message held the flag.

## Impact

An unauthenticated attacker can read the privileged manager's user ID from the public post API, predict the password-reset token from that public ID and the approximate server time, reset the manager's password, and log in as the manager. In this lab the manager's confidential inbox contained the master recovery key flag; in a real application the same chain could expose any password-reset-protected account.

The forgot-password endpoint also exposed account existence through different response bodies and timings, and unused reset tokens stayed valid across subsequent reset requests.

## Root cause

The password-reset token was generated as `SHA-256(user_id + int(time.time() * 1000))` instead of from a cryptographically secure random source. The `user_id` was public in `/api/posts`, and the only non-public input was the current millisecond timestamp, which could be calibrated from the attacker's own visible reset tokens and guessed within a narrow window. The reset flow also lacked rate limiting and left old unused tokens valid.

## Remediation

- Generate reset tokens with a CSPRNG such as `secrets.token_urlsafe(32)` or `secrets.token_hex(32)`; never derive them from public identifiers or timestamps.
- Store only a hash of the reset token, bind it to one user, enforce a short expiry and single-use consumption, and invalidate all previous tokens when a new one is issued or the password changes.
- Rate-limit and monitor forgot-password and reset-password requests, and return uniform responses/timings for known and unknown accounts.
- Avoid unnecessary exposure of internal user identifiers and require additional verification for sensitive accounts.

## Conclusion

Gourmet Delights exposed every user's SHA-256-like `user_id` and derived password-reset tokens from that ID plus the current epoch millisecond. Tokens from my own reset emails confirmed the formula, and timing calibration narrowed the manager's token to a few hundred milliseconds. The guessed token reset the manager password, and the authenticated mailbox contained the flag.

```text
GET /api/posts
  └─ manager post id=1 → author_id=037099bf...
GET /profile (attacker session)
  └─ hidden user-id=6a6c623d...
POST /forgot-password username=attacker
  └─ GET /api/email/attacker → token
sha256(user_id + str(epoch_ms)) == token
  └─ formula discovered
POST /forgot-password username=manager
  └─ estimate epoch_ms from response timing
candidate_ms window → GET /reset-password/<sha256(manager_uid + str(ms))>
  └─ valid token found at ms 1798648965457
POST /reset-password/<token> → POST /login username=manager → session
GET /api/email/manager
  └─ CONFIDENTIAL message → pwnbox{<redacted>}
```
