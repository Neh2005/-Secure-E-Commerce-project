# utils/security.py
import secrets, datetime
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from flask import current_app, abort
from functools import wraps
from models import DownloadToken, db, Order
from urllib.parse import urlparse, urljoin
import bleach
from flask import request

#Secure URL-safe token for downloads
def generate_token():
    return secrets.token_urlsafe(48)

# Create and store a one-time, expiring download token bound to a specific order and product.
def save_download_token(order_id, product_id, ttl_seconds=3600):
    token = generate_token()
    expires = datetime.datetime.utcnow() + datetime.timedelta(seconds=ttl_seconds)
    dt = DownloadToken(token=token, order_id=order_id, product_id=product_id, expires_at=expires)
    db.session.add(dt)
    db.session.commit()
    return token


# Validate that a download token is valid, unexpired, unused, and belongs to the requesting user.
def validate_and_consume_token(token_str, user_id):
    token = DownloadToken.query.filter_by(token=token_str).first()
    if not token:
        return False, "Invalid token"
    if token.used:
        return False, "Already used"
    if token.expires_at < datetime.datetime.utcnow():
        return False, "Expired"
    order = Order.query.get(token.order_id)
    if order.buyer_id != user_id:
        return False, "Not owner"
    token.used = True
    db.session.commit()
    return True, token


# routes can be accessed by users with specific roles
def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            from flask_login import current_user
            if not current_user.is_authenticated or current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator


 # constant delay to reduce timing side-channels
SLEEP_SECONDS = 0.35 

# Sanitize and validate a 'next' URL to prevent open redirects and off-site navigation.
def safe_next(next_raw: str) -> str:
    candidate = bleach.clean(next_raw or "", strip=True)
    if not candidate:
        return ""
    ref = urlparse(request.host_url)
    test = urlparse(urljoin(request.host_url, candidate))
    if test.scheme in ("http", "https") and ref.netloc == test.netloc:
        path = test.path or "/"
        return path + (("?" + test.query) if test.query else "")
    return ""
