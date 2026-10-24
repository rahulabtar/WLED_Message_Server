# WLED Message Server

A Flask web form and durable SQLite queue for sending scrolling messages to a
WLED device. A single playback scheduler handles first displays, delayed replays,
playlist restoration, and waking hours in America/Chicago.

## Raspberry Pi OS Lite

See [the Raspberry Pi installation guide](raspberry_pi/README.md) for virtual
environment setup, the production launcher, and automatic startup with systemd.
Cloudflare Tunnel is configured separately.

## Local Windows use

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Open `http://localhost:5000/ledmessageboard`. Set the WLED address and playback
settings in `app.py`. This entry point uses Flask's development server; use the
Pi launcher for deployment.

## Tests

```powershell
.venv\Scripts\python.exe -m unittest test_playback
```

Tests use temporary databases and mocked WLED requests.

## Saved messages

`messages.db` is created beside `app.py` and is excluded from Git. Stop the
application before copying the database between machines. Keep passwords,
private SSH keys, and tunnel credentials outside this repository.
