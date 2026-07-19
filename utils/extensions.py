# Authentication/utils/extensions.py
# Defines the shared rate-limiter instance (no default limits); specific security limits added per-route in app.py.
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# No global default limits; 
limiter = Limiter(key_func=get_remote_address, default_limits=[])
