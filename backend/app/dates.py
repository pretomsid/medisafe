"""Dates sent by the browser are the patient's local date, but the server runs in UTC. In Bangladesh (UTC+6) the
patient's "today" is the server's tomorrow between midnight and 6 am, so "not in the future" is checked against the
latest date anywhere on Earth (UTC+14), not the server's own date."""
from datetime import datetime, timedelta, timezone


def latest_today():
    """The latest calendar date it is anywhere right now: no patient's local "today" is after this."""
    return (datetime.now(timezone.utc) + timedelta(hours=14)).date()
