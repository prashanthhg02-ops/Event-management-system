# Event-management-system
# Gather Event Manager

A lightweight event-management web application built with Python's standard library and SQLite. No third-party packages or database server are required.

## Features

- Create, edit, and delete events
- Store event date, time, location, description, and attendee capacity
- Collect RSVPs and prevent duplicate registrations by email
- Track attendee counts and show remaining capacity
- Keep data persistently in a local SQLite database

## Run

1. Install Python 3.9 or newer.
2. From this folder, run:

   ```powershell
   python app.py
   ```

3. Open <http://127.0.0.1:8000>.

The `events.db` database file is created automatically next to `app.py` on first launch. Stop the server with `Ctrl+C`.
