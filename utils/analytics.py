# utils/analytics.py
# to record and store the activity in all the pages to the EventLog
from models import db, EventLog
from flask import request
from datetime import datetime

def log_event(user_id, event, item_id=None, meta=None):
    try:
        e = EventLog(
            user_id=user_id,
            event=str(event)[:64],
            item_id=item_id,
            meta=(meta or {}),
            created_at=datetime.utcnow(),
        )
        db.session.add(e)
        db.session.commit()
    except Exception:
        # Never break the user flow on analytics failure
        db.session.rollback()


def log_pageview(user_id=None):
    """Call this from a before_request hook for every page view."""
    log_event(user_id, 'PAGE_VIEW')
