from flask import Flask, render_template, request, jsonify
from datetime import datetime, timedelta
import time
import threading
import sqlite3
import os

app = Flask(__name__)

DB_PATH = os.path.join(os.path.dirname(__file__), "reminders.db")

notifications = []           # in-memory notification queue for web UI
notifications_lock = threading.Lock()
thread_started = False  # Prevent multiple background threads in debug mode


def init_db():
    """Create reminders table if it doesn't exist."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message TEXT NOT NULL,
                time_str TEXT NOT NULL,
                display TEXT,
                run_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def add_db_reminder(message: str, time_str: str, display: str, run_at_iso: str):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO reminders (message, time_str, display, run_at) VALUES (?, ?, ?, ?)",
            (message, time_str, display, run_at_iso),
        )
        conn.commit()
        return cur.lastrowid


def get_due_reminders(now_iso: str):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, message, time_str, display, run_at FROM reminders WHERE run_at <= ? ORDER BY run_at",
            (now_iso,),
        )
        return cur.fetchall()


def delete_db_reminder(rem_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM reminders WHERE id = ?", (rem_id,))
        conn.commit()


# Use in-page/web modal notifications only. Keep a harmless no-op notify()
def notify(title: str, message: str):
    # Notifications are delivered to the web UI via the notifications queue.
    return


print("[notify] using web-modal notifications")

# ensure DB exists at startup
init_db()


def reminder_checker():
    """Background thread that checks DB for due reminders, queues notifications and deletes them."""
    while True:
        now = datetime.now()
        now_iso = now.isoformat()
        try:
            due = get_due_reminders(now_iso)
            if due:
                for rem in due:
                    rem_id, message, time_str, display, run_at = rem
                    display_text = display or time_str or run_at
                    print(f"\n🔔 Reminder (queued): {message} ({display_text})\n")
                    with notifications_lock:
                        notifications.append({
                            "id": rem_id,
                            "message": message,
                            "display": display_text,
                            "run_at": run_at
                        })
                    # remove from DB after queuing
                    try:
                        delete_db_reminder(rem_id)
                    except Exception as e:
                        print(f"[db-delete-error] id={rem_id} error={e}")
        except Exception as e:
            print(f"[reminder-check-error] {e}")
        time.sleep(5)  # lower poll interval for better responsiveness


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/add_reminder", methods=["POST"])
def add_reminder():
    data = request.get_json()
    message = data.get("message")
    time_str = data.get("time")  # Format: "HH:MM"
    date_str = data.get("date")  # Optional: "YYYY-MM-DD"
    days = data.get("days")      # Optional: integer days from now
    weekday = data.get("weekday")  # Optional: weekday name, e.g. "monday"

    if not message or not time_str:
        return jsonify({"status": "error", "message": "Missing message or time"}), 400

    now = datetime.now()
    try:
        remind_time = datetime.strptime(time_str, "%H:%M").time()
    except ValueError:
        return jsonify({"status": "error", "message": "Invalid time format"}), 400

    # Determine the target date
    target_date = None

    # 1) explicit date
    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"status": "error", "message": "Invalid date format (YYYY-MM-DD)"}), 400
        run_at_candidate = datetime.combine(target_date, remind_time)
        if run_at_candidate <= now:
            return jsonify({"status": "error", "message": "Specified date/time is in the past"}), 400

    # 2) days offset
    elif days is not None:
        try:
            days_int = int(days)
            if days_int < 0:
                raise ValueError()
        except Exception:
            return jsonify({"status": "error", "message": "Invalid 'days' value; must be non-negative integer"}), 400
        target_date = (now + timedelta(days=days_int)).date()

    # 3) weekday
    elif weekday:
        WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        w = weekday.strip().lower()
        if w not in WEEKDAYS:
            return jsonify({"status": "error", "message": "Invalid weekday name"}), 400
        target_weekday = WEEKDAYS.index(w)  # 0 = Monday
        today_weekday = now.weekday()
        days_ahead = (target_weekday - today_weekday) % 7
        candidate_date = (now + timedelta(days=days_ahead)).date()
        run_at_candidate = datetime.combine(candidate_date, remind_time)
        if days_ahead == 0 and run_at_candidate <= now:
            days_ahead = 7
            candidate_date = (now + timedelta(days=days_ahead)).date()
        target_date = candidate_date

    # 4) default next occurrence
    else:
        candidate = datetime.combine(now.date(), remind_time)
        if candidate <= now:
            candidate = candidate + timedelta(days=1)
        target_date = candidate.date()

    run_at = datetime.combine(target_date, remind_time)
    run_at_iso = run_at.isoformat()
    display = date_str or (f"in {days} days" if days is not None else (weekday if weekday else time_str))

    try:
        rem_id = add_db_reminder(message, time_str, display, run_at_iso)
    except Exception as e:
        print(f"[db-insert-error] {e}")
        return jsonify({"status": "error", "message": "Failed to save reminder"}), 500

    print(f"✅ New Reminder Saved (id={rem_id}): '{message}' at {time_str} on {target_date} (runs at {run_at_iso})")
    return jsonify({"status": "success", "run_at": run_at_iso, "id": rem_id})


def start_background_thread():
    """Start reminder thread only once."""
    global thread_started
    if not thread_started:
        thread_started = True
        thread = threading.Thread(target=reminder_checker, daemon=True)
        thread.start()


@app.before_request
def before_request_func():
    start_background_thread()


@app.route("/test_notify")
def test_notify():
    """Queue a test notification and return which notifier is used."""
    with notifications_lock:
        notifications.append({
            "message": "This is a test notification from reminder_app",
            "display": "test",
            "run_at": datetime.now().isoformat()
        })
    return jsonify({"status": "sent", "notifier": "web-modal"})


@app.route("/notifications", methods=["GET"])
def get_notifications():
    """Return queued notifications for the web UI and clear the queue."""
    with notifications_lock:
        pending = list(notifications)
        notifications.clear()
    return jsonify({"notifications": pending})


# optional: list scheduled reminders (for debugging / UI enhancements)
@app.route("/scheduled", methods=["GET"])
def scheduled_list():
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, message, time_str, display, run_at FROM reminders ORDER BY run_at")
        rows = cur.fetchall()
    items = [{"id": r[0], "message": r[1], "time": r[2], "display": r[3], "run_at": r[4]} for r in rows]
    return jsonify({"scheduled": items})


if __name__ == "__main__":
    # disable the reloader to avoid duplicated background threads during development
    app.run(debug=True, use_reloader=False)
