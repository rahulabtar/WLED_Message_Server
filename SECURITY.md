# Security policy

This project controls a physical LED display and stores visitor-provided text.
It is intended for a trusted audience behind deployment access controls.
There is no formal security audit or guaranteed response schedule.

## Current boundaries

- There is no application login, moderation queue, or CSRF protection. Anyone with access can submit text to the physical display.
- `/sent/<token>` uses a random 256-bit bearer token. Anyone possessing the link
  can view that confirmation; keep links private. Old numeric links return 404.
  Links persist until the associated message is deleted and may appear in access logs.
- The 100-message pending queue limit does not limit request traffic or total
  database growth. Completed records are retained until manually removed.
- Message text is printed during playback and may appear in service logs.
  Database backups, logs, and local inspection output can contain personal data.
- Communication to WLED uses HTTP on the local network. Keep the device on a
  trusted or isolated network; do not forward its API port to the internet.

Input length and color checks, parameterized SQL, Jinja escaping, JSON encoding,
and JavaScript `textContent` provide useful protections. They do not replace
authentication, abuse prevention, or a deployment security review.

## Deployment baseline

1. Use the Pi Waitress launcher for deployment. Its default bind address is
   `127.0.0.1`. The Windows development launcher binds to `0.0.0.0`.
2. If using Cloudflare Tunnel, require an access policy for the entire hostname,
   including both the form and confirmation routes. Configure request rate and
   size limits at the edge. The tunnel routing file alone supplies no such policy.
3. Keep WLED reachable only from trusted devices. Expose the web interface
   through HTTPS at the edge; do not expose the Flask development server directly.
4. Run as an unprivileged user. Restrict access to the database, logs, backups,
   and credentials. Stop the service before making a file-copy database backup.
5. Review dependency updates and GitHub security alerts regularly. There are no
   maintained older release branches; use the latest reviewed project revision.

## Secrets and repository hygiene

Never commit tunnel tokens, credential JSON files, `.env` files, private keys,
databases, or real visitor messages. `.gitignore` helps with common local files
but does not remove anything already tracked or present in Git history.

The tracked tunnel configuration is a generic template. Store deployment values
in the ignored `raspberry_pi/cloudflared.local.yml` or outside this repository.
Earlier Git commits may still contain the previous domain and tunnel identifier;
sanitizing the current file does not erase history.

If a credential is committed, revoke or rotate it first, then remove it from the
repository and assess history cleanup. Deleting the latest copy is insufficient.

## Reporting a vulnerability

Use this repository's **Security → Advisories → Report a vulnerability** option
if private vulnerability reporting is enabled. Include the affected revision,
reproduction steps, impact, and a suggested fix if available. Use synthetic
messages and redact credentials and personal data.

If that option is unavailable, open an issue asking for a private reporting
channel without publishing exploit details, credentials, or visitor data.

## Submission abuse controls

Accepted submissions are limited to 3 per minute and 10 per hour per visitor IP,
with a 10-minute duplicate name/message check and a hidden bot field. SQLite
stores keyed IP hashes and removes expired rate records during requests and
worker cycles. These controls do not prevent distributed spam. Confirmation
links are bearer secrets, not accounts.

Only enable `TRUST_CLOUDFLARE=1` with a loopback listener behind cloudflared.
The app trusts CF-Connecting-IP only from loopback peers; local processes are
therefore trusted. Direct deployments ignore forwarded client-IP headers.
