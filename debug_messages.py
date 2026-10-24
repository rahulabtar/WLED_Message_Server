"""Inspect and manage saved WLED messages in messages.db.

Run from the same folder as app.py and messages.db:
    python debug_messages.py
"""

from datetime import datetime
from pathlib import Path
import sqlite3

DB_FILE = "messages.db"


def show_messages(conn):
    rows = conn.execute(
        "SELECT id, name, message, color, submitted_at, next_replay "
        "FROM messages ORDER BY id"
    ).fetchall()

    if not rows:
        print("\nNo saved messages.\n")
        return

    print(f"\nSaved messages ({len(rows)}):")
    for message_id, name, message, color, submitted_at, next_replay in rows:
        submitted = datetime.fromtimestamp(submitted_at).strftime("%Y-%m-%d %H:%M")
        replay = datetime.fromtimestamp(next_replay).strftime("%Y-%m-%d %H:%M")
        print(f'  ID {message_id}: {name} says "{message}"')
        print(f"      Color: {color} | Submitted: {submitted} | Next replay: {replay}")
    print()


def delete_message(conn):
    show_messages(conn)
    raw_id = input("Enter the message ID to delete (or Enter to cancel): ").strip()
    if not raw_id:
        return
    try:
        message_id = int(raw_id)
    except ValueError:
        print("Invalid ID. Please enter a number.")
        return

    row = conn.execute(
        "SELECT name, message FROM messages WHERE id = ?", (message_id,)
    ).fetchone()
    if row is None:
        print("No message with that ID.")
        return

    print(f'You are about to delete ID {message_id}: {row[0]} says "{row[1]}"')
    if input("Are you sure? Type YES to delete: ").strip() != "YES":
        print("Cancelled.")
        return

    with conn:
        conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))
    print(f"Deleted message ID {message_id}.")


def clear_database(conn):
    count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    print(f"\nWARNING: This will permanently delete all {count} saved messages.")
    if input("Type DELETE ALL to confirm: ").strip() != "DELETE ALL":
        print("Cancelled.")
        return

    with conn:
        conn.execute("DELETE FROM messages")
    print(f"Deleted {count} saved messages. Database table preserved.")


def main():

    with sqlite3.connect(DB_FILE, timeout=5) as conn:
        while True:
            print("\n=== WLED MESSAGE DATABASE DEBUGGER ===")
            print("1. View saved messages")
            print("2. Delete one message")
            print("3. Clear all saved messages")
            print("4. Exit")
            choice = input("Choose an option: ").strip()
            if choice == "1":
                show_messages(conn)
            elif choice == "2":
                delete_message(conn)
            elif choice == "3":
                clear_database(conn)
            elif choice == "4":
                print("Goodbye.")
                break
            else:
                print("Invalid option. Choose 1-4.")


if __name__ == "__main__":
    main()
