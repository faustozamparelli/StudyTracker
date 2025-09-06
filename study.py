#!/usr/bin/env python3
import sqlite3, argparse, datetime, os, sys

DB_PATH = os.path.expanduser("/Users/faustozamparelli/Documents/Developer/StudyTracker/study_log.db")

def connect():
    return sqlite3.connect(DB_PATH)

def start_session(topic):
    conn = connect()
    cur = conn.cursor()
    now = datetime.datetime.now()
    cur.execute("""
        INSERT INTO study_sessions (session_date, start_time, topic)
        VALUES (?, ?, ?)
    """, (now.date().isoformat(), now.isoformat(), topic))
    conn.commit()
    conn.close()
    print(f"✅ Started session at {now.strftime('%H:%M')} ({topic})")

def end_session():
    conn = connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT session_id, start_time FROM study_sessions
        WHERE end_time IS NULL
        ORDER BY start_time DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    if not row:
        print("⚠️ No open session to end.")
        sys.exit(1)

    session_id, start_time = row
    now = datetime.datetime.now()
    cur.execute("""
        UPDATE study_sessions
        SET end_time = ?
        WHERE session_id = ?
    """, (now.isoformat(), session_id))
    conn.commit()
    conn.close()
    print(f"✅ Ended session at {now.strftime('%H:%M')}")

def pause_session():
    conn = connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT session_id, session_date FROM study_sessions
        WHERE end_time IS NULL
        ORDER BY start_time DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    if not row:
        print("⚠️ No active session to pause.")
        sys.exit(1)

    session_id, session_date = row
    now = datetime.datetime.now()

    # Check if already paused
    cur.execute("""
        SELECT pause_id FROM study_pauses
        WHERE session_id = ? AND pause_end IS NULL
    """, (session_id,))
    if cur.fetchone():
        print("⚠️ Session is already paused.")
        sys.exit(1)

    cur.execute("""
        INSERT INTO study_pauses (session_id, pause_start, session_date)
        VALUES (?, ?, ?)
    """, (session_id, now.isoformat(), session_date))
    conn.commit()
    conn.close()
    print(f"⏸️ Paused session {session_id} at {now.strftime('%H:%M')}")

def unpause_session():
    conn = connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT pause_id FROM study_pauses
        WHERE pause_end IS NULL
        ORDER BY pause_start DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    if not row:
        print("⚠️ No paused session to unpause.")
        sys.exit(1)

    pause_id = row[0]
    now = datetime.datetime.now()
    cur.execute("""
        UPDATE study_pauses
        SET pause_end = ?
        WHERE pause_id = ?
    """, (now.isoformat(), pause_id))
    conn.commit()
    conn.close()
    print(f"▶️ Unpaused at {now.strftime('%H:%M')}")

def duration_report():
    conn = connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT session_id, session_date, start_time, end_time, topic
        FROM study_sessions
        WHERE end_time IS NOT NULL
        ORDER BY start_time DESC
        LIMIT 5
    """)
    sessions = cur.fetchall()

    for sid, sdate, start, end, topic in sessions:
        start_dt = datetime.datetime.fromisoformat(start)
        end_dt = datetime.datetime.fromisoformat(end)
        total = (end_dt - start_dt).total_seconds()

        # Subtract pauses
        cur.execute("""
            SELECT pause_start, pause_end FROM study_pauses
            WHERE session_id = ?
        """, (sid,))
        pauses = cur.fetchall()
        paused_secs = sum(
            (datetime.datetime.fromisoformat(pe) - datetime.datetime.fromisoformat(ps)).total_seconds()
            for ps, pe in pauses if pe is not None
        )
        minutes = int((total - paused_secs) // 60)
        print(f"📘 {sdate} [{topic}] {minutes} min")

    conn.close()

def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")

    start_p = subparsers.add_parser("start", help="Start a study session")
    start_p.add_argument("topic", nargs="?", default="", help="Topic label")

    subparsers.add_parser("stop", help="End the last session")
    subparsers.add_parser("pause", help="Pause current session")
    subparsers.add_parser("unpause", help="Unpause session")
    subparsers.add_parser("report", help="Show last 5 sessions with durations")

    args = parser.parse_args()
    if args.command == "start":
        start_session(args.topic)
    elif args.command == "stop":
        end_session()
    elif args.command == "pause":
        pause_session()
    elif args.command == "unpause":
        unpause_session()
    elif args.command == "report":
        duration_report()
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
