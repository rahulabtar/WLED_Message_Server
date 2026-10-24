"""Generate a systemd unit for this checkout; run as your normal Pi user."""
import argparse
from pathlib import Path
import pwd
import shlex
import sys


def systemd_quote(value):
    # Escape systemd specifiers and quoted argument characters.
    return '"' + str(value).replace('%', '%%').replace('\\', '\\\\').replace('"', '\\"') + '"'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default=pwd.getpwuid(__import__('os').getuid()).pw_name)
    args = parser.parse_args()
    account = pwd.getpwnam(args.user)
    if account.pw_uid == 0:
        parser.error("Use a normal login user, not root. Run without sudo.")
    root = Path(__file__).resolve().parents[1]
    python = root / ".venv" / "bin" / "python"
    if not python.is_file():
        parser.error("Create .venv and install raspberry_pi/requirements.txt first.")
    output = root / "raspberry_pi" / "wled-message-server.service"
    unit = f"""[Unit]
Description=WLED message server and playback scheduler
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User={account.pw_name}
Group={pwd.getpwuid(account.pw_uid).pw_gid}
WorkingDirectory={str(root).replace('%', '%%')}
Environment=PYTHONUNBUFFERED=1
EnvironmentFile=-/etc/default/wled-message-server
ExecStart={systemd_quote(python)} {systemd_quote(root / 'raspberry_pi' / 'run_server.py')}
Restart=always
RestartSec=5
NoNewPrivileges=true
UMask=0077

[Install]
WantedBy=multi-user.target
"""
    output.write_text(unit, encoding="utf-8", newline="\n")
    print(f"Generated {output}\nRun these commands to enable the service:")
    print(f"sudo install -m 644 {shlex.quote(str(output))} /etc/systemd/system/wled-message-server.service")
    print("sudo systemctl daemon-reload")
    print("sudo systemctl enable --now wled-message-server")


if __name__ == "__main__":
    if sys.platform != "linux":
        raise SystemExit("Run this installer on the Raspberry Pi, not Windows.")
    main()
