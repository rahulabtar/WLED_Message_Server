from flask import Flask, abort, redirect, request, render_template_string, url_for
import sqlite3
import requests
import threading
from contextlib import closing, contextmanager
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import random
import secrets
import hashlib
import hmac
import ipaddress
import time
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024
TRUST_CLOUDFLARE = False
RATE_MINUTE = 3
RATE_HOUR = 10
WLED_IP = "192.168.1.180"
WLED_URL = f"http://{WLED_IP}/json/state"
WLED_TIMEOUT = 5
MESSAGE_DISPLAY_TIME = 30
DEFAULT_FONT_SIZE = 192
DEFAULT_Y_POSITION = 17
REPLAY_MIN = 3 * 60 * 60
REPLAY_MAX = 5 * 60 * 60
MAX_DISPLAYS = 4
PLAYLIST_PRESET = 2
SLEEP_PRESET = 46
TIMEZONE = "America/Chicago"
# Monday=0 ... Sunday=6; minutes since local midnight.
WAKING_HOURS = {day: ((540, 1410) if day in (4, 5) else (420, 1260))
                for day in range(7)}
POLL_INTERVAL = 5
PLAYLIST_GRACE = 5 * 60
MAX_NAME_LENGTH = 20
MAX_MESSAGE_LENGTH = 100
MAX_QUEUE_SIZE = 100
DB_FILE = str(Path(__file__).resolve().with_name("messages.db"))
RAHUL_QUOTES = (
    "Your truth will now bless Rahul's eyes",
    "Bonus points if you put emoticons :D",
    "Now that's wisdom... I think...",
    "Yeah, I wanna hear the story behind this one",
    "The best insights can sound a little humourous",
    "I like this one, but I don't know why",
    "Oh yeah, Monchito would love this one",
    "10/10 would read again",
    "Wow, you should be a philospher! Or a comedian. Or both.",
    "This ones got spice!",
    "This one does warm my heart.",
    "Ohhhhh that's a david thing to say",
    "This one is a bit of a thinker",
)
def validate_config():
    ZoneInfo(TIMEZONE)
    if set(WAKING_HOURS) != set(range(7)):
        raise ValueError("Configure waking hours for all seven days")
    for start, end in WAKING_HOURS.values():
        if not 0 <= start < end <= 1440:
            raise ValueError("Waking hours must be a same-day interval")
    for preset in (PLAYLIST_PRESET, SLEEP_PRESET):
        if type(preset) is not int or not 1 <= preset <= 250:
            raise ValueError("Preset IDs must be integers from 1 to 250")


def waking_now(timestamp=None):
    local = datetime.fromtimestamp(time.time() if timestamp is None else timestamp,
                                   ZoneInfo(TIMEZONE))
    start, end = WAKING_HOURS[local.weekday()]
    return start <= local.hour * 60 + local.minute < end


@contextmanager
def database_connection():
    # sqlite's own context manager commits/rolls back but does not close.
    with closing(sqlite3.connect(DB_FILE)) as conn:
        with conn:
            yield conn


def init_database():
    with database_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, message TEXT NOT NULL, color TEXT NOT NULL,
                submitted_at REAL NOT NULL, next_replay REAL NOT NULL,
                display_count INTEGER NOT NULL DEFAULT 0,
                last_displayed_at REAL
            )
        """)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(messages)")}
        if "display_count" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN display_count INTEGER NOT NULL DEFAULT 0")
        if "last_displayed_at" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN last_displayed_at REAL")
        if "confirmation_token" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN confirmation_token TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS confirmation_tokens ON messages(confirmation_token)")
        conn.execute("CREATE TABLE IF NOT EXISTS spam_settings (id INTEGER PRIMARY KEY CHECK(id=1), secret TEXT NOT NULL)")
        conn.execute("INSERT OR IGNORE INTO spam_settings VALUES (1, ?)", (secrets.token_hex(32),))
        conn.execute("CREATE TABLE IF NOT EXISTS submissions (visitor TEXT NOT NULL, submitted_at REAL NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS submissions_time ON submissions(submitted_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS delivery_order ON messages(display_count, next_replay, submitted_at)")


def pending_message(first_only=False):
    with database_connection() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("""
            SELECT * FROM messages
            WHERE display_count = 0 OR
                  (? = 0 AND display_count < ? AND next_replay <= ?)
            ORDER BY CASE WHEN display_count = 0 THEN 0 ELSE 1 END,
                     CASE WHEN display_count = 0 THEN submitted_at ELSE next_replay END, id
            LIMIT 1
        """, (int(first_only), MAX_DISPLAYS, time.time())).fetchone()
        return dict(row) if row else None


def record_display(message_id):
    now = time.time()
    with database_connection() as conn:
        row = conn.execute("SELECT display_count FROM messages WHERE id = ?",
                           (message_id,)).fetchone()
        if row is None or row[0] >= MAX_DISPLAYS:
            return
        # Completed records retain a numeric next_replay for legacy schemas.
        next_replay = (now + random.uniform(REPLAY_MIN, REPLAY_MAX)
                       if row[0] < MAX_DISPLAYS - 1 else now)
        conn.execute("""
            UPDATE messages SET display_count = display_count + 1,
                last_displayed_at = ?, next_replay = ?
            WHERE id = ? AND display_count < ?
        """, (now, next_replay, message_id, MAX_DISPLAYS))


def calculate_speed(message):
    length = len(message)
    if length <= 15:
        return 150
    if length <= 30:
        return 190
    if length <= 50:
        return 220
    return 255


def display_message(message, color):
    # Convert HTML color (#FF0000) into RGB
    color = color.lstrip("#")
    r = int(color[0:2], 16)
    g = int(color[2:4], 16)
    b = int(color[4:6], 16)
    speed = calculate_speed(message)
    data = {
        "on": True,
        "bri": 128,
        "seg": [{
            "id": 0,
            "start": 0,
            "stop": 52,
            "n": message,
            # Scrolling Text effect
            "fx": 122,
            "sx": speed,
            # Effect settings
            "ix": 128,
            "pal": 0,
            "c1": 0,
            "c2": DEFAULT_FONT_SIZE,
            "c3": DEFAULT_Y_POSITION,
            "col": [
                [r, g, b],
                [0, 0, 0],
                [61, 174, 255]
            ]
        }]
    }
    response = requests.post(
        WLED_URL,
        json=data,
        timeout=WLED_TIMEOUT,
    )
    response.raise_for_status()
    print(
        f'Displaying "{message}" '
        f'at speed {speed}'
    )
    print("WLED response:", response.status_code)


def get_wled_state(timeout=WLED_TIMEOUT):
    response = requests.get(WLED_URL, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    # /json/state returns the state directly; /json wraps it in "state".
    return data.get("state", data)


class QuietHours(Exception):
    """Playback reached the sleeping-hours boundary."""


def load_preset(preset):
    if preset == PLAYLIST_PRESET and not waking_now():
        raise QuietHours()
    response = requests.post(WLED_URL, json={"on": True, "ps": preset},
                             timeout=WLED_TIMEOUT)
    response.raise_for_status()
    # Presets load asynchronously. Verify the saved playlist actually started.
    if preset == PLAYLIST_PRESET:
        for _ in range(10):
            time.sleep(0.2)
            if not waking_now():
                raise QuietHours()
            if get_wled_state().get("pl", -1) == preset:
                return
        raise RuntimeError(f"WLED did not restart playlist {preset}")


def play_queued_message(message):
    if not waking_now():
        raise QuietHours()
    display_message(f'{message["name"]} says "{message["message"]}"', message["color"])
    deadline = time.monotonic() + MESSAGE_DISPLAY_TIME
    while True:
        if not waking_now():
            raise QuietHours()
        check_started = time.monotonic()
        get_wled_state(timeout=1)
        if not waking_now():
            raise QuietHours()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(max(0, min(remaining, 1 - (time.monotonic() - check_started))))
    record_display(message["id"])


class PlaybackScheduler:
    """The sole owner of WLED commands. Durable message state lives in SQLite."""

    def __init__(self):
        self.connected = False
        self.awake = None
        self.mode = None
        self.grace_until = 0

    def step(self):
        get_wled_state()
        awake = waking_now()
        if not self.connected or self.awake != awake:
            self.mode = None
            self.grace_until = 0
        self.connected, self.awake = True, awake
        if not awake:
            if self.mode != "sleep":
                load_preset(SLEEP_PRESET)
                self.mode = "sleep"
            return

        message = pending_message(first_only=True)
        if message:
            self.mode = "message"
            play_queued_message(message)
            # Drain first displays before starting the playlist grace interval.
            if pending_message(first_only=True) is None:
                load_preset(PLAYLIST_PRESET)
                self.mode = "playlist"
                self.grace_until = time.monotonic() + PLAYLIST_GRACE
            return

        if self.mode != "playlist":
            load_preset(PLAYLIST_PRESET)
            self.mode = "playlist"
            self.grace_until = time.monotonic() + PLAYLIST_GRACE
        if time.monotonic() < self.grace_until:
            return
        message = pending_message()
        if message:
            self.mode = "message"
            play_queued_message(message)
            load_preset(PLAYLIST_PRESET)
            self.mode = "playlist"

    def tick(self):
        try:
            self.step()
        except QuietHours:
            self.mode = None
            self.awake = False
            try:
                load_preset(SLEEP_PRESET)
                self.mode = "sleep"
            except (requests.RequestException, ValueError, RuntimeError):
                self.connected = False
                app.logger.exception("Could not apply sleeping preset")
        except (requests.RequestException, ValueError, RuntimeError, sqlite3.Error):
            self.connected = False
            self.mode = None
            app.logger.exception("Playback failed; pending messages will be retried")


def message_worker():
    scheduler = PlaybackScheduler()
    while True:
        scheduler.tick()
        # First displays drain without an additional five-second gap.
        with database_connection() as conn:
            conn.execute("DELETE FROM submissions WHERE submitted_at <= ?", (time.time() - 3600,))
        time.sleep(0 if scheduler.connected and scheduler.mode == "message" else POLL_INTERVAL)


HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{% if sent %}Your message was sent!{% else %}Send Rahul a Message!{% endif %}</title>
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: Arial, sans-serif;
            max-width: 600px;
            margin: 40px auto;
            padding: 20px;
        }
        h1 { text-align: center; }
        label { display: block; font-weight: bold; }
        input {
            width: 100%;
            padding: 10px;
            margin: 5px 0 20px;
            font-size: 16px;
        }
        input[type="color"] {
            display: block;
            width: 100%;
            height: 50px;
            padding: 5px;
            border: 1px solid #bbb;
            border-radius: 8px;
            background: #fff;
            -webkit-appearance: none;
            appearance: none;
            cursor: pointer;
        }
        input[type="color"]::-webkit-color-swatch-wrapper { padding: 0; }
        input[type="color"]::-webkit-color-swatch {
            border: 0;
            border-radius: 4px;
        }
        input[type="color"]::-moz-color-swatch {
            border: 0;
            border-radius: 4px;
        }
        button {
            width: 100%;
            padding: 12px;
            font-size: 18px;
            cursor: pointer;
            margin-top: 10px;
        }
        #simulation { margin-top: 30px; }
        #matrix {
            width: 100%;
            aspect-ratio: 5.2 / 1;
            background: #111;
            border: 3px solid #333;
            border-radius: 8px;
            overflow: hidden;
            position: relative;
        }
        #simulationText {
            position: absolute;
            white-space: nowrap;
            font-family: monospace;
            font-size: 30px;
            font-weight: bold;
            top: 50%;
            transform: translateY(-50%);
            left: 100%;
        }
        .hint { color: #666; text-align: center; margin-top: 8px; }
        .sent-page {
            min-height: calc(100svh - 80px);
            display: flex;
            flex-direction: column;
            justify-content: center;
            position: relative;
            z-index: 1;
        }
        .sent-page h1 { margin-bottom: 8px; }
        .sent-page #simulation { margin: 48px 0; }
        .send-another {
            align-self: center;
            margin-top: auto;
            padding: 12px 20px;
            border: 1px solid #ddd;
            border-radius: 8px;
            color: #555;
            font-size: 15px;
            text-decoration: none;
        }
        .send-another:hover { background: #f5f5f5; }
        #confetti {
            position: fixed;
            inset: 0;
            overflow: hidden;
            pointer-events: none;
            z-index: 2;
        }
        .confetti-piece {
            position: absolute;
            top: -20px;
            width: 8px;
            height: 14px;
            animation: confetti-fall 3s ease-in forwards;
        }
        @keyframes confetti-fall {
            to { transform: translate(var(--drift), 105vh) rotate(720deg); opacity: 0; }
        }
        @media (max-width: 480px) {
            body { margin: 12px auto; padding: 20px 16px; }
            h1 { font-size: 27px; }
            .sent-page { min-height: calc(100svh - 64px); }
        }
        @media (prefers-reduced-motion: reduce) {
            .confetti-piece { animation: none; display: none; }
        }
    </style>
</head>
<body>
    <main{% if sent %} class="sent-page"{% endif %}>
        {% if sent %}
        <h1>Your message was sent!</h1>
        <p class="hint">{{ quote }}</p>
        {% else %}
        <h1>&#128161; Send Rahul a Message on the LED Message Board</h1>
        <form id="messageForm" method="POST" action="{{ url_for('home') }}">
            <div hidden aria-hidden="true"><label>Leave empty<input name="website" tabindex="-1" autocomplete="off"></label></div>
            <label for="name">Name</label>
            <input type="text" id="name" name="name" placeholder="Your name" maxlength="20" required>
            <label for="message">Message</label>
            <input type="text" id="message" name="message" placeholder="Type your message..." maxlength="100" required>
            <label for="color">Color</label>
            <input type="color" id="color" name="color" value="#ff0000">
            <button type="button" id="simulateButton">Simulate Animation</button>
            <button type="submit">Display Message</button>
        </form>
        {% endif %}
        <div id="simulation" aria-label="Message animation preview">
            {% if not sent %}<h2>Preview</h2>{% endif %}
            <div id="matrix"><div id="simulationText">Preview</div></div>
            {% if not sent %}<div class="hint">This is a preview &mdash; it does not control the LEDs.</div>{% endif %}
        </div>
        {% if sent %}
        <a class="send-another" href="{{ url_for('home') }}">Send another</a>
        {% endif %}
    </main>
    {% if sent %}<div id="confetti" aria-hidden="true"></div>{% endif %}
    <script>
        const simulationText = document.getElementById("simulationText");
        const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        function playPreview(name, message, color) {
            const fullMessage = `${name} says "${message}"`;
            simulationText.style.transition = "none";
            simulationText.textContent = fullMessage;
            simulationText.style.color = color;
            if (reducedMotion) {
                simulationText.style.left = "0";
                return;
            }
            const length = fullMessage.length;
            const speed = length <= 15 ? 150 : length <= 30 ? 190 : length <= 50 ? 220 : 255;
            const duration = Math.max(3000, 9000 - speed * 20);
            simulationText.style.left = "100%";
            // Apply the starting position before beginning the transition.
            void simulationText.offsetWidth;
            simulationText.style.transition = `left ${duration}ms linear`;
            simulationText.style.left = `-${simulationText.offsetWidth}px`;
        }

        {% if sent %}
        const submitted = {{ submitted | tojson }};
        requestAnimationFrame(() => {
            playPreview(submitted.name, submitted.message, submitted.color);
        });
        if (!reducedMotion) {
            const confetti = document.getElementById("confetti");
            const colors = ["#ff6161", "#ffc857", "#5ad6aa", "#639aff", "#c783ed"];
            for (let i = 0; i < 55; i++) {
                const piece = document.createElement("span");
                piece.className = "confetti-piece";
                piece.style.left = `${Math.random() * 100}%`;
                piece.style.backgroundColor = colors[i % colors.length];
                piece.style.animationDelay = `${Math.random() * 0.6}s`;
                piece.style.setProperty("--drift", `${Math.random() * 160 - 80}px`);
                confetti.appendChild(piece);
            }
            setTimeout(() => confetti.remove(), 4000);
        }
        {% else %}
        document.getElementById("simulateButton").addEventListener("click", () => {
            const name = document.getElementById("name").value.trim();
            const message = document.getElementById("message").value.trim();
            if (!name || !message) {
                alert("Please enter a name and message.");
                return;
            }
            playPreview(name, message, document.getElementById("color").value);
        });
        {% endif %}
    </script>
</body>
</html>
"""


@app.route("/ledmessageboard", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        if request.form.get('website', ''):
            return "Submission rejected.", 400
        name = request.form["name"]
        message = request.form["message"]
        color = request.form["color"]
        name = name.strip()
        message = message.strip()
        if len(name) > MAX_NAME_LENGTH:
            return "Name is too long.", 400
        if len(message) > MAX_MESSAGE_LENGTH:
            return "Message is too long.", 400
        if not name or not message:
            return "Name and message are required.", 400
        if len(color) != 7 or color[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):
            return "Invalid color.", 400
        now = time.time()
        confirmation_token = secrets.token_urlsafe(32)
        with database_connection() as conn:
            # Serialize capacity checking and insertion across simultaneous requests.
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM submissions WHERE submitted_at <= ?", (now - 3600,))
            address = request.remote_addr or 'unknown'
            if TRUST_CLOUDFLARE and address in ('127.0.0.1', '::1'):
                try:
                    address = str(ipaddress.ip_address(request.headers.get('CF-Connecting-IP', '')))
                except ValueError:
                    return "Missing valid visitor address.", 400
            secret = conn.execute("SELECT secret FROM spam_settings WHERE id=1").fetchone()[0]
            visitor = hmac.new(bytes.fromhex(secret), address.encode(), hashlib.sha256).hexdigest()
            minute, hour = conn.execute("SELECT COALESCE(SUM(submitted_at > ?), 0), COUNT(*) FROM submissions WHERE visitor=?", (now - 60, visitor)).fetchone()
            if minute >= RATE_MINUTE or hour >= RATE_HOUR:
                return "Please wait before sending another message.", 429, {'Retry-After': '60' if minute >= RATE_MINUTE else '3600'}
            duplicate = conn.execute("SELECT 1 FROM messages WHERE name=? AND message=? AND submitted_at>? LIMIT 1", (name, message, now - 600)).fetchone()
            if duplicate:
                return "This message was already submitted. Please wait before sending it again.", 429, {'Retry-After': '600'}
            count = conn.execute("SELECT COUNT(*) FROM messages WHERE display_count < ?",
                                 (MAX_DISPLAYS,)).fetchone()[0]
            if count >= MAX_QUEUE_SIZE:
                return "Message queue is currently full. Try again later.", 429
            cursor = conn.execute("""
                INSERT INTO messages (name, message, color, submitted_at, next_replay, confirmation_token)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, message, color, now, now, confirmation_token))
            conn.execute("INSERT INTO submissions VALUES (?, ?)", (visitor, now))
        response = redirect(url_for("sent", token=confirmation_token), code=303)
        response.headers['Cache-Control'] = 'no-store'
        return response
    return render_template_string(HTML, sent=False)


@app.route("/sent/<token>")
def sent(token):
    if len(token) != 43 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in token):
        abort(404)
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute(
            "SELECT name, message, color FROM messages WHERE confirmation_token = ?",
            (token,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        abort(404)
    submitted = dict(zip(("name", "message", "color"), row))
    response = app.make_response(render_template_string(
        HTML, sent=True, submitted=submitted, quote=random.choice(RAHUL_QUOTES)
    ))
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response


if __name__ == "__main__":
    validate_config()
    init_database()
    threading.Thread(target=message_worker, daemon=True).start()
    app.run(host="0.0.0.0", port=5000)
