from datetime import date, time
from contextlib import contextmanager
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "events.db"


@contextmanager
def connect():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                event_date TEXT NOT NULL,
                event_time TEXT NOT NULL,
                location TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                capacity INTEGER NOT NULL CHECK (capacity > 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS attendees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (event_id, email)
            );
            """
        )


def safe(value):
    return escape(str(value), quote=True)


def layout(content, notice=""):
    notice_html = f'<p class="notice">{safe(notice)}</p>' if notice else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Gather — Event Manager</title>
  <link rel="stylesheet" href="/style.css">
</head>
<body>
  <header class="topbar">
    <a class="brand" href="/">Gather<span>.</span></a>
    <span class="topbar-note">Your events, in one place</span>
  </header>
  <main>
    {notice_html}
    {content}
  </main>
  <footer>Gather Event Manager · Powered by SQLite</footer>
</body>
</html>"""


def event_form(event=None):
    event = event or {}
    editing = bool(event)
    action = f"/events/{event['id']}/update" if editing else "/events/create"
    value = lambda field, default="": safe(event.get(field, default))
    return f"""
    <section class="panel form-panel">
      <div class="section-heading">
        <div>
          <p class="eyebrow">{'UPDATE DETAILS' if editing else 'GET STARTED'}</p>
          <h2>{'Edit event' if editing else 'Create an event'}</h2>
        </div>
      </div>
      <form method="post" action="{action}" class="event-form">
        <label>Event name<input name="title" maxlength="120" required value="{value('title')}" placeholder="e.g. Summer rooftop social"></label>
        <div class="field-row">
          <label>Date<input type="date" name="event_date" required value="{value('event_date')}"></label>
          <label>Time<input type="time" name="event_time" required value="{value('event_time')}"></label>
        </div>
        <label>Location<input name="location" maxlength="160" required value="{value('location')}" placeholder="Venue or address"></label>
        <div class="field-row">
          <label>Attendee capacity<input type="number" name="capacity" min="1" max="100000" required value="{value('capacity', '50')}"></label>
        </div>
        <label>Description<textarea name="description" rows="3" maxlength="2000" placeholder="What should guests know?">{value('description')}</textarea></label>
        <div class="form-actions">
          <button class="button primary" type="submit">{'Save changes' if editing else 'Create event'}</button>
          {f'<a class="button subtle" href="/">Cancel</a>' if editing else ''}
        </div>
      </form>
    </section>"""


def event_card(event):
    attendees = event["attendee_count"]
    remaining = max(0, event["capacity"] - attendees)
    full = remaining == 0
    return f"""
    <article class="event-card">
      <div class="event-date"><span>{safe(date.fromisoformat(event['event_date']).strftime('%b'))}</span><strong>{safe(date.fromisoformat(event['event_date']).day)}</strong></div>
      <div class="event-main">
        <div class="event-title-row"><h3>{safe(event['title'])}</h3><span class="capacity {'full' if full else ''}">{'FULL' if full else f'{remaining} SPOTS LEFT'}</span></div>
        <p class="event-meta"><span>◷ {safe(time.fromisoformat(event['event_time']).strftime('%I:%M %p').lstrip('0'))}</span><span>⌖ {safe(event['location'])}</span></p>
        {f'<p class="description">{safe(event["description"])}</p>' if event['description'] else ''}
        <div class="attendee-summary">{attendees} / {event['capacity']} attending</div>
        <div class="attendee-list">{''.join(f'<span class="attendee-chip">{safe(person["name"])}</span>' for person in event['attendees']) or '<span class="empty-attendees">No RSVPs yet</span>'}</div>
        {'' if full else f"""
        <form class="rsvp-form" method="post" action="/events/{event['id']}/rsvp">
          <input name="name" maxlength="100" required placeholder="Your name" aria-label="Your name">
          <input name="email" type="email" maxlength="254" required placeholder="Email address" aria-label="Email address">
          <button class="button primary compact" type="submit">RSVP</button>
        </form>"""}
        <div class="card-actions">
          <a href="/events/{event['id']}/edit">Edit event</a>
          <form method="post" action="/events/{event['id']}/delete" onsubmit="return confirm('Delete this event and all its RSVPs?')">
            <button type="submit" class="link-button danger">Delete event</button>
          </form>
        </div>
      </div>
    </article>"""


def home_page(notice=""):
    with connect() as db:
        events = db.execute(
            """
            SELECT e.*, COUNT(a.id) AS attendee_count
            FROM events e LEFT JOIN attendees a ON a.event_id = e.id
            GROUP BY e.id
            ORDER BY e.event_date, e.event_time, e.id
            """
        ).fetchall()
        details = []
        for event in events:
            attendees = db.execute(
                "SELECT name FROM attendees WHERE event_id = ? ORDER BY registered_at",
                (event["id"],),
            ).fetchall()
            details.append({**dict(event), "attendees": attendees})

    content = f"""
    <section class="hero">
      <div>
        <p class="eyebrow">EVENT DASHBOARD</p>
        <h1>Make a little<br><em>something happen.</em></h1>
        <p class="hero-copy">Plan gatherings, keep the details together, and see who's coming.</p>
      </div>
      <div class="hero-mark" aria-hidden="true">✳</div>
    </section>
    <div class="dashboard">
      {event_form()}
      <section class="events-section">
        <div class="section-heading events-heading">
          <div><p class="eyebrow">YOUR CALENDAR</p><h2>Upcoming events <span class="count">{len(details)}</span></h2></div>
        </div>
        {''.join(event_card(event) for event in details) if details else '<div class="empty-state"><span class="empty-icon">✳</span><h3>Your next great event starts here.</h3><p>Create an event to add it to your calendar.</p></div>'}
      </section>
    </div>"""
    return layout(content, notice)


class EventHandler(BaseHTTPRequestHandler):
    def send_html(self, body, status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, path):
        self.send_response(303)
        self.send_header("Location", path)
        self.end_headers()

    def form_data(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        return {key: values[0].strip() for key, values in parse_qs(raw).items()}

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            notice = parse_qs(urlparse(self.path).query).get("message", [""])[0]
            self.send_html(home_page(notice))
            return
        if path == "/style.css":
            css = (ROOT / "style.css").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/css; charset=utf-8")
            self.send_header("Content-Length", str(len(css)))
            self.end_headers()
            self.wfile.write(css)
            return
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "events" and parts[2] == "edit":
            try:
                event_id = int(parts[1])
            except ValueError:
                self.send_error(404)
                return
            with connect() as db:
                event = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if event is None:
                self.send_error(404)
                return
            content = f'<section class="edit-page"><a class="back-link" href="/">← Back to events</a>{event_form(dict(event))}</section>'
            self.send_html(layout(content))
            return
        self.send_error(404)

    def do_POST(self):
        parts = urlparse(self.path).path.strip("/").split("/")
        data = self.form_data()
        if parts == ["events", "create"] or (len(parts) == 3 and parts[0] == "events" and parts[2] == "update"):
            editing = parts[1] != "create"
            try:
                title = data.get("title", "").strip()
                event_date = date.fromisoformat(data.get("event_date", ""))
                event_time = time.fromisoformat(data.get("event_time", ""))
                location = data.get("location", "").strip()
                capacity = int(data.get("capacity", ""))
                description = data.get("description", "").strip()
                if not title or not location or capacity < 1 or capacity > 100000:
                    raise ValueError
            except (ValueError, TypeError):
                self.send_html(home_page("Please provide a valid title, date, time, location, and capacity."), 400)
                return
            with connect() as db:
                if editing:
                    try:
                        event_id = int(parts[1])
                    except ValueError:
                        self.send_error(404)
                        return
                    cursor = db.execute(
                        """UPDATE events SET title=?, event_date=?, event_time=?, location=?,
                           description=?, capacity=? WHERE id=?""",
                        (title, event_date.isoformat(), event_time.isoformat(timespec="minutes"), location, description, capacity, event_id),
                    )
                    if cursor.rowcount == 0:
                        self.send_error(404)
                        return
                else:
                    db.execute(
                        """INSERT INTO events (title, event_date, event_time, location, description, capacity)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (title, event_date.isoformat(), event_time.isoformat(timespec="minutes"), location, description, capacity),
                    )
            self.redirect("/")
            return

        if len(parts) == 3 and parts[0] == "events":
            try:
                event_id = int(parts[1])
            except ValueError:
                self.send_error(404)
                return
            if parts[2] == "delete":
                with connect() as db:
                    db.execute("DELETE FROM events WHERE id = ?", (event_id,))
                self.redirect("/")
                return
            if parts[2] == "rsvp":
                name = data.get("name", "").strip()
                email = data.get("email", "").strip().lower()
                if not name or len(name) > 100 or len(email) > 254 or "@" not in email:
                    self.redirect("/?message=Enter+a+valid+name+and+email")
                    return
                with connect() as db:
                    event = db.execute(
                        "SELECT capacity, (SELECT COUNT(*) FROM attendees WHERE event_id = events.id) AS count FROM events WHERE id = ?",
                        (event_id,),
                    ).fetchone()
                    if event is None:
                        self.send_error(404)
                        return
                    existing = db.execute(
                        "SELECT 1 FROM attendees WHERE event_id = ? AND email = ?",
                        (event_id, email),
                    ).fetchone()
                    if existing:
                        self.redirect("/?message=That+email+is+already+registered")
                        return
                    if event["count"] >= event["capacity"]:
                        self.redirect("/?message=This+event+is+full")
                        return
                    try:
                        db.execute("INSERT INTO attendees (event_id, name, email) VALUES (?, ?, ?)", (event_id, name, email))
                    except sqlite3.IntegrityError:
                        self.redirect("/?message=That+email+is+already+registered")
                        return
                self.redirect("/")
                return
        self.send_error(404)

    def log_message(self, format_string, *args):
        print(f"{self.address_string()} - {format_string % args}")


if __name__ == "__main__":
    initialize_database()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), EventHandler)
    print("Gather is running at http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Gather.")
        server.server_close()
