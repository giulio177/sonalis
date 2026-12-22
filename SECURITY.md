# Security Policy

## Supported versions

Security fixes are released on the latest minor version line (`latest` / `edge` Docker tags). Older pinned tags are not backported.

| Version | Supported |
| --- | --- |
| Latest release (`0.5.x`) | Yes |
| Earlier releases | No |

## Reporting a vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, use GitHub's private vulnerability reporting for this repository:

- Open the **Security** tab -> **Advisories** -> **Report a vulnerability** at https://github.com/giulio177/sonalis/security/advisories/new.

Include as much detail as possible:

- Affected endpoint, component, or Docker configuration
- Steps to reproduce or proof of concept
- Potential impact and any suggested mitigation

You can expect an acknowledgement within a few days. Once a fix is verified, a patched release will be published and credited if you wish.

## Deployment security notes

- Sonalis serves plain HTTP on port 8000 and is designed for a trusted LAN, VPN (Tailscale, WireGuard), or a TLS-terminating reverse proxy.
- Set `SONALIS_SECRET` in `.env` to keep the session token encryption key separate from `/app/data` backups.
- Keep `backend/data` private; it holds configuration, SQLite sessions, and encrypted Jellyfin credentials.
