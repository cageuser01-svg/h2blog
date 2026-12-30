---
title: "OneVault: leaking Alfresco 5.1.0 through an unauthenticated Solr API"
date: 2026-12-29
source: "https://pwnbox.io/challenges/onevault"
description: "A PwnBox lab on Alfresco Community 5.1.0 where an exposed Solr tracking API leaked metadata and document text without authentication, and a shared starter password finished the job."
tags: [alfresco, solr, idor, ctf, pwnbox]
---

OneVault was a PwnBox lab: an Alfresco Community 5.1.0 document management stack where the Share web tier sits in front of a repository webapp. The goal was to reach the migration workspace and recover the migration token — the flag. The hints pointed toward an IDOR-style issue and Alfresco CVEs/advisories, including SA-7.

**Result:** the flag `pwnbox{<redacted>}` was sitting on the `r.mertens` user dashboard. The entry point was the unauthenticated Alfresco Solr tracking API (`/alfresco/service/api/solr/*`), which exposed usernames, document metadata, and document text by numeric `nodeId`. A leaked HR memo described the "standard starter password" practice, and one employee account still used it.

## Fingerprinting the stack

Three PwnBox instances rotated during the engagement — each expired after roughly an hour — and all three behaved identically.

1. `GET /share/page/` returned a 9,251-byte custom OneVault login page titled `OneVault » Login`, "Powered by Alfresco Share 5.1 Community Edition". Its form posted `username`, `password`, `success=/share/page/`, and `failure=/share/page/?error=true` to `/share/page/dologin`.

2. `GET /alfresco/service/api/server` returned `200` with the repository fingerprint:

```json
{"data":{"id":"d1e5f7a2-3b4c-4d6e-8f90-a1b2c3d4e5f6","edition":"Community","version":"5.1.0 (r127059-b7)","schema":9003}}
```

3. Every other `/share/page/*` path rendered the same 9,251-byte login page for unauthenticated requests. `/share/res/<path>` returned synthetic stubs based only on extension (`/* resource */`, 15 bytes, for `.js` and most paths; `/* stylesheet */` for `.css`). No real client JS bundles existed to audit.

4. Protected repository surfaces consistently returned `401` with `WWW-Authenticate: Basic realm="Alfresco"`. That included `/alfresco/service/api/people`, `/sites`, `/groups`, `/metadata`, `/dictionary`, `/version`, `/tasks`, `/workflow-instances`, `/node/content/...`, `/nodes`, `/upload`, `/alfresco/service/index`, `/alfresco/service/slingshot/*`, `/alfresco/service/cmis`, `/alfresco/webdav/*`, and `/alfresco/api/-default-/public/alfresco/versions/1/*`. Unknown API families returned the custom 238-byte Tomcat 404 page.

5. `GET /share/page/dologout` returned `302` to `/share/page/`. `POST /share/page/dologin` with invalid details returned the 9,388-byte error page with an authentication alert and no `Set-Cookie`.

## Checking the hinted CVE and SA-7 paths

The hints pointed at Alfresco CVEs and SA-7 (`MNT-12301`, the FileContentStore content-URL path traversal fixed in Alfresco 4.1.10/4.2.4). Both tracks were dead ends on this target.

**CVE-2026-26336** is the `/share/page/resource/` traversal in newer Share versions. I tried literal and encoded variants (`..;/`, `..%3b/`, `%2e%2e%3b/`, `..%2f`, `%2e%2e%2f`, `%252e%252e%252f`, `..%5c`, `....//`, `..%c0%af`, and depths 1–5) against `WEB-INF/web.xml`, `alfresco-global.properties`, `share-config.xml`, and keystores. Every `/share/page/resource/*` request returned the 9,251-byte login page, and every `/share/res/*` traversal returned the 15-byte placeholder.

**SA-7 / MNT-12301** targets `/alfresco/dr?contentUrl=store://../../...`. `/alfresco/dr`, `/alfresco/dr/`, `/alfresco/service/dr`, `/alfresco/s/dr`, legacy `/alfresco/d/*`, `/alfresco/download/*`, and `/alfresco/proxy?endpoint=...` all returned `404`. The only content endpoint found, `/alfresco/service/api/node/content/...`, required Basic auth.

## The login oracle

No default or contextual password worked for `admin`, and the header, cookie, ticket, and Flask session-cookie forgery probes all failed. But `POST /alfresco/service/api/login` had a type quirk:

```http
POST /alfresco/service/api/login HTTP/1.1
Content-Type: application/json

{"username":"admin","password":null}
```

That returned `500`, while a nonexistent user returned `403`. The handler was checking whether the username existed before touching password verification, which gave a reliable username oracle. Testing around 200 candidate usernames showed only `admin` existed at that point.

## Finding the unauthenticated Solr tracking API

**Unauthenticated Solr tracking API exposure and `nodeId` IDOR (high).**

Reading the real Alfresco 5.1 webscript descriptors from the `alfresco-remote-api` source was the turning point. The Solr tracking family (`/api/solr/*`) is declared with `<authentication>none</authentication>` because it expects a separate Solr-specific authentication layer (`SOLRAuthenticationFilter`, controlled by `solr.secureComms`). The lab exposed these webscripts directly.

```http
GET /alfresco/service/api/solr/aclchangesets HTTP/1.1
```

That returned `200` with a 519-byte JSON body: five change sets (IDs 1–5, each `aclCount: 1`). The transactions endpoint was open too:

```http
GET /alfresco/service/api/solr/transactions HTTP/1.1
```

`200`, 60,982 bytes: 500 transactions (IDs 1–500, one update each, zero deletes).

A `GET` on `/alfresco/service/api/solr/nodes`, `/metadata`, `/acls`, and `/aclsReaders` returned `405` — the routes existed and wanted POST. Sending the field names from the real Alfresco `NodesGet`/`NodesMetaDataGet` classes worked without credentials:

```http
POST /alfresco/service/api/solr/metadata HTTP/1.1
Content-Type: application/json

{"nodeIds":[1,2,3]}
```

The response carried node metadata: id, nodeRef, type, `aclId`, owner, properties, paths, and aspects. Sending bulk arrays of `nodeIds` covering 1–1,000,000 enumerated the whole mock repository. There were 36 nodes, including:

- person nodes `1001` `admin`, `1002` `e.harper`, `1003` `d.okafor`, `1004` `r.mertens`;
- content nodes `5001` `price_list_2016.txt` (aclId 3), `5002` `salary_review_confidential.txt` (aclId 4), `5003` `operations_handbook_2016.txt` (aclId 2), `5004` `employment_contract_template.txt` (aclId 4), `5005` `infrastructure_notes.txt` (aclId 2).

The ACLs were doing their job: `POST /api/solr/aclsReaders` showed ACL 3 was restricted to the `field-services` SiteManager/SiteCollaborator groups plus `GROUP_svc_integration` and `ROLE_OWNER`, with `GROUP_EVERYONE` denied. ACL 4 was limited to the `hr-portal` SiteManager group, `GROUP_HR`, and `ROLE_OWNER`, also with `GROUP_EVERYONE` denied. The Solr API simply ignored all of it.

The content read endpoint was the same story:

```http
GET /alfresco/service/api/solr/textContent?nodeId=5002 HTTP/1.1
```

It returned the plain-text content of any document without authentication or ACL checks. Full `200` responses came back for:

- `nodeId=5001` (aclId 3, field-services only, 392 bytes): internal price list with SKU/partner prices, ending "Confidential - internal pricing, not for distribution."
- `nodeId=5002` (aclId 4, HR only, 285 bytes): `INTERNAL MEMO - confidential / Subject: staff portal migration`, saying all employees sign in to Alfresco Share for the migration workspace and that new/temporary accounts get the standard starter password until changed.
- `nodeId=5003` (86 bytes): operations handbook.
- `nodeId=5004` (aclId 4, 95 bytes): confidential employment contract template.
- `nodeId=5005` (90 bytes): `Internal hosts: repo01, solr01, db01 (10.0.0.0/24). secureComms=none. Migration pending.`

That leaked `secureComms=none` note explains the whole thing: Alfresco's Solr filter passes traffic straight through in that mode.

## From leaked metadata to a login

The Solr data supplied valid employee usernames (`e.harper`, `d.okafor`, `r.mertens`) and the starter-password practice. The JSON login oracle independently confirmed all four accounts existed.

A small contextual list of common onboarding/starter passwords — 23 candidates, tested sequentially at about one request per second per host — went against the three employee accounts. `e.harper` and `d.okafor` did not accept any candidate. **`r.mertens` authenticated with the standard starter password `<redacted-password>`**:

```http
POST /alfresco/service/api/login HTTP/1.1
Content-Type: application/json

{"username":"r.mertens","password":"<redacted-password>"}
```

That returned `200` with `<ticket>TICKET_<redacted-ticket></ticket>`. The mock's repository API did not accept that ticket, Basic credentials, or Share sessions on protected endpoints, so I went back to the Share login form directly:

```http
POST /share/page/dologin HTTP/1.1
Content-Type: application/x-www-form-urlencoded

username=r.mertens&password=<redacted-password>&success=/share/page/&failure=/share/page/?error=true
```

`200` with an 8,661-byte page titled `OneVault » User Dashboard`. No cookie was needed; the response itself rendered the authenticated dashboard. It listed recent documents, activity, and a **Migration workspace** card: "Action required — Your migration token has been provisioned. Copy it to complete onboarding." The migration token displayed there was `pwnbox{<redacted>}`.

## Impact

- **Unauthenticated disclosure of all repository metadata and document content.** Anyone with no account can enumerate every node ID and read names, paths, owners, ACL IDs, and document text. Confirmed reads include an HR-confidential salary review and contract template (ACL 4) and a field-services price list (ACL 3), even though `GROUP_EVERYONE` was denied on both ACLs.
- **Credential and token compromise.** The same API disclosed employee usernames and an internal memo describing the starter-password policy. The still-active starter password on `r.mertens` allowed login to that employee's Share dashboard and exposed the migration-workspace token.
- **Secondary exposure:** the JSON login handler leaked account existence through a `500` vs `403` discrepancy on `password: null`.

## Root cause

- The repository's Solr tracking webscripts (`/alfresco/service/api/solr/*`) are meant for repository-to-Solr communication and are declared `<authentication>none</authentication>`, relying on a Solr-specific authentication layer. In this deployment `solr.secureComms=none` — confirmed in the leaked `infrastructure_notes.txt` — and the endpoints were reachable from the Share-facing web tier, so they accepted unauthenticated requests.
- The Solr endpoints trust caller-supplied numeric `nodeId`s and return node metadata and text content without any user-context or ACL check. That is a broken object-level authorization/IDOR issue on top of the missing service authentication.
- The environment tolerated a shared "standard starter password" for new/temporary accounts with no forced first-login change or expiry, and `r.mertens` still had it.

## Remediation

1. **Do not expose the Solr tracking API.** Block `/alfresco/service/api/solr/*` at the reverse proxy/WAF and restrict repository-to-Solr traffic to the Solr host on a private network. Run with `solr.secureComms=https` (mutual TLS or the encrypted Solr authentication filter), never `none` on a reachable interface.
2. **Enforce service and object authorization.** The Solr API should require service authentication and must not return content or metadata for arbitrary `nodeId`s to callers without an authorized Solr context. Audit and log all Solr API access.
3. **Fix account provisioning.** Replace shared starter passwords with unique, high-entropy one-time activation links or passwords per user, force a password change on first login, expire unused starter credentials, and disable temporary accounts when they are no longer needed.
4. **Fix the login oracle.** Validate request types before user lookup, handle non-string passwords without exceptions, and return uniform status/messages for all failed logins.

## Conclusion

The hinted traversal and SA-7 paths were dead ends on this target. The Alfresco Solr tracking API, however, was left exposed with `secureComms=none`. It acted as an unauthenticated object oracle: numeric `nodeIds` returned metadata and text content without ACL checks. That leak provided employee usernames, confidential documents, and the starter-password hint. One account still used the shared starter password, which exposed the migration token.

```text
Unauthenticated attacker
        |
        v
GET /alfresco/service/api/solr/transactions        -> 200
GET /alfresco/service/api/solr/aclchangesets       -> 200
        |
        v
POST /alfresco/service/api/solr/metadata
  {"nodeIds":[1..1000000]}  -> 36 nodes
  person: admin, e.harper, d.okafor, r.mertens
  content: 5001 price_list, 5002 salary_review_confidential,
           5003 handbook, 5004 contract_template, 5005 infra_notes
        |
        v
GET /alfresco/service/api/solr/textContent?nodeId=5002
  -> confidential memo: "standard starter password"
GET /alfresco/service/api/solr/textContent?nodeId=5001
  -> protected field-services price list (IDOR proof)
        |
        v
POST /share/page/dologin   r.mertens : <redacted-password>
  -> 200 OneVault » User Dashboard
  -> Migration workspace card -> migration token

FLAG: pwnbox{<redacted>}
```
