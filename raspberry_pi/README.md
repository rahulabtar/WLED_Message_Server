# Raspberry Pi OS Lite installation

These launchers use the existing `app.py`; no desktop is required. The Windows
startup remains `python app.py`. The Pi runs one process containing Waitress and
one playback thread. Do not run the Windows server against the same WLED device
while the Pi server is active.

## Get connected

On the Pi, run `hostname -I` to find its LAN address. `127.0.1.1` is a loopback
address and cannot be used to SSH into the Pi from your PC. Enable SSH using
`sudo raspi-config` if needed, then connect from your PC using
`ssh YOUR_USER@YOUR_PI_LAN_IP`.

## Install

Run these commands on the Pi as your normal login user. First copy or clone the
project into your home directory, then `cd` into its root folder (the folder
containing `app.py`).

```bash
sudo apt update
sudo apt install -y python3 python3-venv git curl
python3 -m venv .venv
.venv/bin/python -m pip install -r raspberry_pi/requirements.txt
.venv/bin/python -m unittest test_playback
```

To preserve existing messages, stop the Windows app and copy `messages.db` into
this project root before starting the Pi server. Otherwise a new database is
created automatically. Databases are excluded from Git; transfer them separately.
Keep the project directory writable by your login user.

Verify that the Pi can reach WLED:

```bash
curl --max-time 5 http://192.168.1.180/json/state
```

## Try it in the terminal

```bash
.venv/bin/python raspberry_pi/run_server.py
```

From a second SSH session:

```bash
curl -I http://127.0.0.1:5000/ledmessageboard
```

Stop the foreground server with Ctrl+C before enabling the service.

The defaults retain the existing WLED address and America/Chicago schedule.
Optional environment variables are `WLED_IP`, `TIMEZONE`, `DB_FILE`, `HOST`, and
`PORT`. Use an absolute path for `DB_FILE`; its parent directory must exist and
be writable. For example:

```bash
WLED_IP=192.168.1.180 .venv/bin/python raspberry_pi/run_server.py
```

The default web address is localhost only. For temporary access from another
device on your LAN, set `HOST=0.0.0.0` and browse to
`http://YOUR_PI_LAN_IP:5000/ledmessageboard`.

## Start automatically on boot

Generate a service matching your actual username and checkout location:

```bash
.venv/bin/python raspberry_pi/setup_service.py
```

Run the three commands printed by that script. It generates the unit locally;
it does not install or start it itself. Keep the project at its current location,
or regenerate and reinstall the service after moving it.

To override settings for the service, create
`/etc/default/wled-message-server` with `sudo nano` and add the needed values:

```text
WLED_IP=192.168.1.180
TIMEZONE=America/Chicago
HOST=127.0.0.1
PORT=5000
```

After editing settings or updating the Python files:

```bash
sudo systemctl restart wled-message-server
sudo systemctl status wled-message-server
journalctl -u wled-message-server -n 50 --no-pager
```

Use `journalctl -u wled-message-server -f` for live logs. The service restarts
after a process exit and starts after reboot. The scheduler retries WLED network
failures and preserves pending messages in SQLite. An unexpected interruption
during playback may cause that message to be shown again.

## Your Cloudflare Tunnel

Install and manage the tunnel separately on the Pi. Point its public hostname
to `http://127.0.0.1:5000`. Forward the whole hostname so both
`/ledmessageboard` and `/sent/...` reach Flask. No tunnel credentials belong in
this repository. Stop the old PC connector when cutting over to the Pi.

The tracked `cloudflared.yml` is a generic template. Copy it to
`raspberry_pi/cloudflared.local.yml` (ignored by Git), then replace
`YOUR_TUNNEL_ID` and `messages.example.com` with your deployment values.
Validate the local file with
`cloudflared tunnel --config raspberry_pi/cloudflared.local.yml ingress validate`
before installing it as `/etc/cloudflared/config.yml` and restarting cloudflared.
Keep authentication tokens outside Git, such as `/etc/cloudflared/token`, with
root-only read permissions. Existing installed tunnel configuration is unaffected
by changes to this repository template.

## Updates and backups

After pulling updates, install requirements again and restart the service.
Back up `messages.db` with the service stopped, then start it again. The Pi
launcher prevents duplicate Pi launchers using the same database, but cannot
prevent a separately running Windows app or another database from controlling
the same WLED device.

## Spam protection behind Cloudflare Tunnel

For a localhost-only service reached exclusively through cloudflared, add
`TRUST_CLOUDFLARE=1` and `HOST=127.0.0.1` to the service environment file. This
uses Cloudflare visitor addresses for the 3/minute and 10/hour submission limits.
Leave trust disabled for direct LAN access. Shared public IPs share a limit.
Duplicate names/messages are blocked for 10 minutes; a hidden field rejects
simple bots. No third-party CAPTCHA is required.
