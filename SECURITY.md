# Security Policy

> **Publication Status:** **NOT READY FOR PUBLIC PUBLICATION** — A private security reporting email address has not yet been confirmed by the maintainer.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.0.x` | Yes |
| `< 1.0.0` (Milestone pre-releases) | No |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Report vulnerabilities privately to:
* **Security Contact:** `[SECURITY_CONTACT_EMAIL_REQUIRED — NOT READY FOR PUBLICATION]`

Please include:
1. A clear description of the vulnerability and affected component (e.g., `.doda.json` parser, SVG sanitization, NL interpreter, or Windows installer).
2. Minimal steps to reproduce or a proof-of-concept `.doda.json` / command input.
3. Expected vs. actual behavior and potential impact.

## Verifying Official Releases

Verify downloaded Windows `.zip` and `-Setup.exe` artifacts against the official `SHA256SUMS.txt` published with each release:

```powershell
Get-FileHash .\DesktopOverlayDrawingAssistant-1.0.0-Setup.exe -Algorithm SHA256
```
