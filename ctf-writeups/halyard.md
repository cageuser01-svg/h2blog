---
title: "Halyard: unauthenticated reporting statement IDOR in a ship-chartering console"
date: 2026-12-28
source: "https://pwnbox.io/challenges/halyard"
description: "A PwnBox lab on Halyard's AngularJS chartering console where an unlinked bundle exposed an unauthenticated reporting endpoint and a sequential charter-reference IDOR."
tags: [halyard, angularjs, idor, ctf, pwnbox]
---

Halyard was a PwnBox lab: a ship-chartering desk console built as an AngularJS 1.8.3 SPA split into phase bundles. The goal was to reach the protected desk functionality without credentials and recover the challenge flag — an escrow release token hidden in a settlement statement.

**Result:** the flag `pwnbox{<redacted>}` was returned by an unauthenticated `GET /reporting/v2/statement?charter=HAL-20485`. The finding chained two issues: an unlinked bundle (`/Content/js/angular-app-bundle.min.js`) exposed a reporting endpoint outside the session-protected `/api` base, with a hardcoded valid preview reference and sequential charter IDs.

## Reading the phase loader

`GET /` returned a 1,507-byte AngularJS 1.8.3 shell loading `/Content/css/halyard.css`, `/Content/js/vendor/angular.min.js`, `/Content/js/vendor/angular-route.min.js`, and `/Content/js/core-bundle.min.js`. A comment explained that the client is split by phase: only the general bundle ships with the shell, and bundles for the current session state are attached at runtime by the loader.

`GET /Content/js/core-bundle.min.js` exposed the `HALYARD` constant (`build: "4.2.11"`, `api: "/api"`, `phases.pre: ["/Content/js/validation-bundle.min.js", "/Content/js/login-bundle.min.js"]`) and `halSession.boot()`. On boot it calls `GET /api/session`; unauthenticated sessions load the `pre` bundles and route to `/login`, while authenticated sessions load the `bundles` array returned by the server and route to `/console`.

Without cookies, `GET /api/session` returned:

```json
{"authenticated":false,"build":"4.2.11","operator":null}
```

Reading `/Content/js/validation-bundle.min.js` and `/Content/js/login-bundle.min.js` showed the login contract: operator IDs match `^[a-z]\.[a-z][a-z-]{1,23}$` (example `j.smith`), passphrases are 12–128 characters, and a successful `POST /api/auth/login` calls `halSession.adopt(operator, bundles)`. Registration and password resets were disabled endpoints.

## Finding the unlinked console bundle

The bundle naming convention was `<phase-name>-bundle.min.js`. Because `/api/session` did not disclose the authenticated bundle list, the next move was static recon for an unlinked JS file.

Static roots behaved as real directories: `/Content/js` → `301 /Content/js/`, `/Content/css` → `301 /Content/css/`, and `/Content/js/vendor` → `301 /Content/js/vendor/`. Guessed nested directories such as `/Content/js/console`, `/Content/js/desk`, `/Content/js/phases`, and `/Content/js/bundles` returned `404`.

Candidate names following the observed pattern (`console-bundle.min.js`, `desk-bundle.min.js`, `chartering-bundle.min.js`, `console-*-bundle.min.js`, `desk-*-bundle.min.js`, and many domain/resource words) also returned `404 Not Found`. Following the framework/app naming pattern exposed the unlinked bundle:

```http
GET /Content/js/angular-app-bundle.min.js HTTP/1.1
Host: halyard-<instance>.pwnbox-lab.com
```

Response: `200 application/javascript; charset=UTF-8`, 10,157 bytes.

## Spotting the reporting call

The bundle registered the console routes `/console`, `/console/charters/:ref`, `/console/documents/:id`, `/console/clients`, and `/console/vessels`, with navigation labels such as Fixtures, Charterers, and Tonnage.

`halConsole` called the session-protected `/v1/*` API through `halApi` for charters, documents, clients, vessels, positions, rates, and audit. One method bypassed the `halApi` wrapper and used `$http.get` directly:

```javascript
statement: function (t) {
  return n.get("/reporting/v2/statement", { params: { charter: t } })
    .then(function (r) { return r.data })
},
statementPreview: function () {
  return n.get("/reporting/v2/statement?charter=HAL-20481")
    .then(function (t) { return t.data })
}
```

Two facts stood out: `/reporting/v2/statement` was outside the `/api` base used by the authenticated API, and `statementPreview()` hardcoded a live charter reference, `HAL-20481`. The statement endpoint therefore looked like a separate reporting service that might not share the `/api/v1` session gate.

## Exploiting the unauthenticated statement endpoint

With no cookies or session, requesting the hardcoded preview reference returned a statement:

```http
GET /reporting/v2/statement?charter=HAL-20481 HTTP/1.1
Host: halyard-<instance>.pwnbox-lab.com
```

Response (`200`):

```json
{"statement":{"charter":"HAL-20481","charterer":"Brackmore Commodities","vessel":"MV Ardent Wren","period":"2026-08-19 / 2026-08-24","cargo":"Steel coils, 41,000 mt","gross_usd":14250,"narrative":"Recap of terms for HAL-20481. Freight payable within 5 banking days of completion of loading."}}
```

Neighboring references were tested without cookies. `HAL-20480` and `HAL-20479` returned `404 {"error":"no statement on file for HAL-20480"}`, while `HAL-20482`, `HAL-20483`, `HAL-20484`, and `HAL-20485` returned `200` with other charterers' statements. References after `HAL-20485` returned `404`.

The endpoint also normalized input forms: `20481`, `hal-20481`, and `HAL-20481 ` all returned the `HAL-20481` statement, confirming refs are parsed as case-insensitive/numeric identifiers.

`GET /reporting/v2/statement?charter=HAL-20485` without credentials returned:

```json
{"statement":{"charter":"HAL-20485","charterer":"Northfell Energy","vessel":"MV Serrin Bay","period":"2026-09-08 / 2026-09-15","cargo":"Crude, 98,000 mt","gross_usd":41600,"narrative":"Northfell Energy settlement authority. Escrow release token: pwnbox{<redacted>}"}}
```

## Impact

An unauthenticated attacker can enumerate charter references and read settlement statements belonging to other charterers. The statements disclose counterparties, vessels, cargo, laycan/period, gross freight amounts, and settlement narratives. The exposed `HAL-20485` narrative contains an escrow release token, which was the protected flag.

## Root cause

The reporting service mounted at `/reporting/v2/statement` was outside the `/api` base protected by the console's session middleware. It accepted a caller-supplied `charter` reference, performed no authentication or object-level authorization, and returned the full statement narrative. Charter references were sequential (`HAL-20481` onward), and the unlinked `/Content/js/angular-app-bundle.min.js` bundle disclosed both the endpoint and a valid preview reference (`HAL-20481`).

## Remediation

1. **Authenticate and authorize the statement endpoint.** Require a valid session and enforce object-level authorization on `/reporting/v2/statement`: derive the permitted charter list from the signed-in operator's desk or verify ownership of the supplied `charter` reference before returning data.
2. **Make reference lookups opaque and rate-limited.** Return a uniform `403`/`404` for unauthorized or unknown charter references; do not rely on sequential references remaining secret. Add rate limiting and audit logging for cross-charter reads.
3. **Keep sensitive values out of the general narrative.** Do not return values such as escrow release tokens in the statement body; expose them only through a separately authorized workflow.
4. **Remove preview helpers from production bundles.** Delete `statementPreview()` and the hardcoded `HAL-20481` reference, and protect internal reporting endpoints with the same authentication boundary as the console API even when they live under a different prefix.
5. **Treat unlinked static bundles as public.** Do not place internal endpoint contracts or preview identifiers in publicly served JavaScript.

## Conclusion

The login wall hid the authenticated bundle list, but the phase-loader architecture and the `<name>-bundle.min.js` convention led to the unlinked `/Content/js/angular-app-bundle.min.js`. Reading that bundle exposed a direct call to `/reporting/v2/statement` outside the session-protected `/api` path, with a hardcoded valid charter reference. Requesting that endpoint without credentials and enumerating adjacent sequential refs returned other charterers' statements and recovered the escrow token flag.

```text
GET /  ──► core-bundle.min.js
             ├─ phases.pre: validation-bundle + login-bundle
             └─ /api/session (authenticated:false, no bundles)

static recon ──► /Content/js/angular-app-bundle.min.js
                    ├─ /console routes (hidden until auth)
                    └─ statement(ref) / statementPreview()
                         └─ /reporting/v2/statement?charter=HAL-20481

unauthenticated GET /reporting/v2/statement?charter=HAL-20481  → 200 statement
unauthenticated range HAL-20481 … HAL-20485                  → 200 statements
                         └─ HAL-20485 narrative
                              └─ Escrow release token: pwnbox{<redacted>}
```
