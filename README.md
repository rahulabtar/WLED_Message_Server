# 💡 WLED Message Board

A personal LED message board that brings messages from a web browser into my
room. Pick a color, preview your message, and send it to a WLED-powered display.

This project brings together my work with LED lighting and Python: a Flask web
interface, a persistent message queue, and a playback scheduler that can run on
Raspberry Pi OS Lite.

**Python · Flask · SQLite · WLED · Raspberry Pi**

[How it works](docs/how-it-works.md) ·
[Raspberry Pi setup](raspberry_pi/README.md) · [Security](SECURITY.md)

<!-- Portfolio media: add a real board photo or a linked demo thumbnail here.
     Use a synthetic message and check the frame for private information.
     Match the centered, 600px-wide media used in Giano and VibeyRoomLight.
     Do not link a live submission form until deployment access controls are ready. -->

## 👋 Send a message to the board

Enter your name, write a short message, and choose its color. The browser preview
shows an approximation of the scrolling animation before you send it.

Once submitted, the message is saved for playback on the physical display. A
confirmation page plays the animation again with a little confetti. Confirmation
means the message is queued; the board may still be asleep or temporarily offline.

## ⚙️ How it works

### Raspberry Pi ↔ ESP32

```mermaid
flowchart LR
    Browser["🌐 Browser form and preview"] -->|Submit message| Server
    subgraph Pi["Raspberry Pi · Python application"]
        Server[Flask web server] -->|Save submission| Queue[(SQLite message queue)]
        Queue -->|Pending messages| Scheduler[Playback scheduler]
        Scheduler -->|Record completed playback| Queue
    end
    Scheduler -->|"LAN HTTP POST · text, color, presets"| ESP32["ESP32 · WLED firmware"]
    Scheduler -->|"LAN HTTP GET · request state"| ESP32
    ESP32 -->|"HTTP responses · status and state"| Scheduler
    ESP32 -->|LED data signal| LEDs["💡 LED display"]
```

<!-- Custom flowchart: replace the Mermaid block above with your own exported
     diagram when ready, for example assets/hardware-flowchart.png.
     Keep LAN addresses, credentials, and private hostnames out of the image. -->

The **Raspberry Pi** hosts the website, stores messages, and decides what to play
and when. The **ESP32** runs WLED, receives commands over the local network, and
generates the animations that drive the LEDs. The Pi also requests WLED state to
check connectivity and verify playlist restoration. These checks do not visually
confirm what appeared on the LEDs.

The web server saves incoming messages, while a single background worker handles
communication with WLED through its HTTP JSON API. That lets the form respond
without waiting for the display to finish an animation.

New messages play before replays. After the new messages finish, the board returns
to its normal lighting playlist. During quiet hours, the scheduler switches to a
sleep preset and holds messages until the next waking period.

| Playback behavior | Current configuration |
| --- | --- |
| Time on screen | 30 seconds per successful playback |
| Replays | Up to four total displays, with randomized 3–5 hour delays |
| Normal lighting | Saved WLED playlist, with a five-minute grace period before replays |
| Waking hours | Fri–Sat: 9:00 AM–11:30 PM; other days: 7:00 AM–9:00 PM |
| Local time | America/Chicago, including daylight saving time |

## 🛠️ Engineering behind the experience

The interesting part goes beyond sending text to an LED display: messages need
an orderly path from submission to playback, even when the device disconnects
or the server restarts.

- **Remembering pending messages:** SQLite stores each submission, display count,
  and next replay time so pending work survives a restart.
- **Coordinating one physical display:** one worker owns WLED commands, keeping
  messages, playlist restoration, and sleep transitions in one place.
- **Recovering from interruptions:** a failed or interrupted playback stays
  pending. A crash before completion is recorded can cause a message to repeat.
- **Running without a desktop:** the Pi launcher uses Waitress, prevents duplicate
  launchers against the same database, and supports automatic startup with systemd.

The project includes regression tests for scheduling, daylight saving boundaries,
queue ordering, database migration, and connection failures. Tests use temporary
storage and mocked WLED requests rather than controlling the real board.

[Read more about the code and design choices →](docs/how-it-works.md)

## 💻 Run it yourself

You will need a WLED device configured for scrolling text and suitable playlist
and sleep presets. The effect settings and display geometry in `app.py` target
my setup, so adapt them for your hardware. Run one server per physical display.

**Raspberry Pi OS Lite:** the [installation guide](raspberry_pi/README.md) covers
Waitress, environment settings, automatic startup, and backups.

<details>
<summary><strong>Local Windows setup and tests</strong></summary>

From the project root:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Set the WLED address and playback settings in `app.py`, then open
`http://localhost:5000/ledmessageboard`.

This entry point uses Flask's development server and binds to all network
interfaces. Use a trusted network and suitable firewall rules; use the Pi
launcher for deployment.

Run the automated tests:

```powershell
.venv\Scripts\python.exe -m unittest test_playback
```

`messages.db` is created beside `app.py` and excluded from Git. Stop the app
before copying it between machines. Completed messages remain stored until
manually deleted; `debug_messages.py` provides a local inspection and deletion
tool. `test.py` is a legacy database inspection script, not an automated test.

</details>

## 📂 Explore the project

| File or folder | What's inside |
| --- | --- |
| [`app.py`](app.py) | Web interface, input validation, queue, and playback scheduler |
| [`test_playback.py`](test_playback.py) | Automated scheduling and route regression tests |
| [`raspberry_pi/`](raspberry_pi/) | Pi launcher, service generator, and deployment instructions |
| [`docs/how-it-works.md`](docs/how-it-works.md) | Lightweight architecture and configuration guide |
| [`SECURITY.md`](SECURITY.md) | Security boundaries and vulnerability reporting |

## 💡 More of my LED work

See [VibeyRoomLight](https://github.com/rahulabtar/VibeyRoomLight) for my WLED room
lighting setup and earlier Arduino / Raspberry Pi lighting work, including demos
and wiring documentation.
