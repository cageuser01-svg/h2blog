---
title: "My First RCE by Reverse Engineering an EXE File With the Help of AI"
date: 2026-12-29
source: "https://blog.voorivex.team/first-rce-via-reverse-engineering-with-ai"
vuln: rce
tags: [rce, reverse-engineering, dotnet, cswsh, websocket, localhost, ai]
---

# EXE reverse engineering with AI -> localhost WebSocket CSWSH -> RCE

JS bundle exposed `$.download('/lm/downSetup.htm', 'down=' + type)`; `.htm` routes were dynamic (login also `.htm`, 404 without referrer).
Fuzzing `down` values found `service`, returning a 1.1MB installer EXE (path traversal variants also tested).
AI-assisted reverse engineering: identify `.NET`/CLR, dump user strings via PowerShell reflection (`Assembly.LoadFile`, `ResolveString`), locate crypto class/key/IV/mode, invoke binary's own decrypt method via reflection when standard libraries fail, map endpoints/protocol.
Installed app exposes local WebSocket server `ws://127.0.0.1:3100` with no Origin or auth validation (CSWSH):
```javascript
var ws = new WebSocket('ws://127.0.0.1:3100');
ws.onopen = function(){ ws.send(JSON.stringify({RUN:'DRIVE', URL:'calc.exe'})); };
ws.onmessage = function(e){ console.log(e.data); ws.close(); };
```
Methods: `GET:'VERSION'`, `RUN:'AUTH' PARAM:'/SSO:$token'`, `RUN:'APP' URL`, `RUN:'DRIVE' URL`; shell metacharacters are literal (`CreateProcessAsUser`, no `cmd`), but `DRIVE` falls through to `explorer.exe "<URL>"` when target app missing -> executable/URL launch from any page, zero clicks.
Fix: validate `Origin` on localhost WebSocket/HTTP services, require per-instance token, do not expose installers unauthenticated.