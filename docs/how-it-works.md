# How it works

The web server accepts messages; one background worker owns communication with
the display. Keeping those responsibilities separate allows the form to respond
without waiting for a 30-second animation.

## One message's journey

1. A visitor enters a name, message, and hex color at `/ledmessageboard`.
   JavaScript can preview scrolling text without contacting the device.
2. Flask checks the fields and saves the message in SQLite. Names are limited
   to 20 characters and messages to 100. The queue permits 100 unfinished
   messages; capacity checking and insertion share a transaction.
3. A redirect opens `/sent/<random-token>` with an animation of the saved submission.
   This confirms storage, not delivery.
4. During waking hours, the worker selects new submissions before due replays
   and sends text and color to WLED's `/json/state` endpoint.
5. After the display interval and successful state checks, it increments the
   saved display count and schedules the next replay, up to four displays total.

## Reliability choices

- **Persistent queue:** scheduling state is stored in SQLite rather than memory.
- **One hardware owner:** a single worker avoids overlapping playback commands.
  Run only one server for a given display. The Pi lock protects the same database
  from duplicate Pi launchers, not from other computers or different databases.
- **Retry instead of discard:** failed or interrupted playback remains pending.
  A crash after display but before recording completion can cause a repeat;
  delivery is not exactly once.
- **Playlist restoration:** after new messages drain, the saved playlist resumes
  with a five-minute grace period before due replays. The worker checks that the
  playlist actually starts.
- **Quiet hours:** the sleep preset applies outside waking hours, including if
  the boundary arrives during a message. Time calculations use `zoneinfo`.

## Configuration at a glance

| Setting | Current default | Where to change it |
| --- | --- | --- |
| WLED address | Private LAN address | `app.py`; Pi also accepts `WLED_IP` |
| Time zone | `America/Chicago` | `app.py`; Pi also accepts `TIMEZONE` |
| Waking hours | Fri–Sat 09:00–23:30; other days 07:00–21:00 | `WAKING_HOURS` in `app.py` |
| Message duration | 30 seconds | `MESSAGE_DISPLAY_TIME` in `app.py` |
| Replay delay / count | 3–5 hours / 4 total displays | `app.py` |
| Playlist / sleep preset | 2 / 46 | `app.py`, matching presets saved on WLED |
| Database | `messages.db` beside `app.py` | Pi accepts `DB_FILE` |
| Pi HTTP listener | `127.0.0.1:5000` | `HOST` / `PORT` environment variables |

The Pi launcher reads environment variables; the Windows `python app.py` entry
point uses the constants directly. Neither entry point automatically loads a
`.env` file. The existing WLED effect settings target the original hardware and
are not a universal display configuration.

## Tests and limitations

`python -m unittest test_playback` exercises scheduling, daylight saving time,
database migration, failure recovery, playlist behavior, and route validation.
Tests mock HTTP requests and use temporary databases; they do not certify real
hardware behavior or perform a security audit.

Completed messages remain in the database until an operator deletes them.
There is no moderation dashboard, account system, automatic retention policy,
or content moderation. Basic submission throttling, duplicate detection, and a hidden bot field are enabled. See [SECURITY.md](../SECURITY.md) before deployment.
