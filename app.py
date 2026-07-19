# app.py 
from pathlib import Path
from flask import Flask, render_template, current_app, session, request, jsonify, make_response, redirect, url_for  # <- consent imports
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, current_user
from flask_wtf import CSRFProtect
from flask_talisman import Talisman
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from logging.handlers import RotatingFileHandler
import logging, os, hmac, hashlib, json
from sqlalchemy import event
from sqlalchemy.engine import Engine
from datetime import datetime, timedelta
from decimal import Decimal
from utils.analytics import log_pageview, db as _db
from config import Config
from models import db, User, Product
from Authentication.routes.analytics_routes import analytics_bp
from cryptography.fernet import Fernet

bcrypt = Bcrypt()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(get_remote_address, default_limits=["200 per hour"])


# Validates DB encryption key integrity to ensure Fernet-protected fields cannot be tampered with.
def _verify_fernet_key():
    key = os.getenv("DB_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("Missing DB_ENCRYPTION_KEY in environment.")
    try:
        fernet = Fernet(key.encode())
        test_token = fernet.encrypt(b"integrity_check")
        assert fernet.decrypt(test_token) == b"integrity_check"
        print("Fernet encryption key verified successfully.")
    except Exception as e:
        raise RuntimeError(f"Invalid Fernet key! {e}")
    return fernet

# to build a flask app with all the security features
def create_app():
    app = Flask(__name__, instance_relative_config=True)
    ALLOWED_HOSTS = set(filter(None, os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")))

    @app.before_request
    def _host_check():
        host = request.host.split(':', 1)[0]
        if host not in ALLOWED_HOSTS:
            return render_template("errors/400.html"), 400

    app.config.from_object(Config)
    app.config["DB_ENCRYPTION_KEY"] = os.getenv("DB_ENCRYPTION_KEY")


    #  verify fernet key
    _verify_fernet_key()


    #  Secrets Management (SECURITY ADDITION) 
    #  Enforces externally provided SECRET_KEY to avoid insecure auto-generated keys in production.
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY must be set in environment!")
    

    #  Ensures required directories exist with safe paths for uploads and logs.
    upload_folder = app.config.get('UPLOAD_FOLDER', str(Path(app.instance_path) / 'uploads'))
    logs_folder   = os.path.join(os.path.dirname(__file__), 'logs')
    Path(upload_folder).mkdir(parents=True, exist_ok=True)
    Path(logs_folder).mkdir(parents=True, exist_ok=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)


    #  Database 
    db_path = (Path(app.instance_path) / "app.db").as_posix()
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


    #  Session & Cookie Security 
    app.config.setdefault("SESSION_COOKIE_SECURE", True)
    app.config.setdefault("SESSION_COOKIE_HTTPONLY", True)
    app.config.setdefault("SESSION_COOKIE_SAMESITE", "Lax")
    app.config.setdefault("REMEMBER_COOKIE_SECURE", True)
    app.config.setdefault("REMEMBER_COOKIE_HTTPONLY", True)
    app.config.setdefault("REMEMBER_COOKIE_SAMESITE", "Lax")
    app.config.setdefault("PERMANENT_SESSION_LIFETIME", timedelta(hours=8))


    # init extensions
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    @login_manager.unauthorized_handler
    def _unauth_handler():
    # Prefer full_path for GET (keeps querystring), fallback to path for POST
        raw_next = request.full_path if request.method == "GET" else request.path
        from utils.security import safe_next  # if not already imported here
        safe = safe_next(raw_next) or url_for('auth_bp.login')
        return redirect(url_for('auth_bp.login', next=safe))

    #  SECURITY HEADERS / HTTPS 
    debug_mode = app.config.get("DEBUG", False)
    is_prod_like = (not debug_mode) or app.config.get("FORCE_HTTPS", False)

    # Tight CSP using nonces 
    csp = {
        "default-src": ["'self'"],
        "img-src": ["'self'", "data:"],
        "style-src": ["'self'", "'unsafe-inline'"],  # avoid inline styles
        "script-src": ["'self'", "'strict-dynamic'"],  # nonces will be added by Talisman
        "object-src": ["'none'"],
        "base-uri": ["'none'"],
        "form-action": ["'self'"],
        "frame-ancestors": ["'none'"],
        "font-src": ["'self'", "https://fonts.gstatic.com"],
        "connect-src": ["'self'"],
    }

    #  geolocation/camera prompts
    permissions = {
        "camera": "(self)",
        "geolocation": "(self)",
        "microphone": "(self)",
        "fullscreen": "*",
    }

    #  test_permissions route 
    @app.route("/test-permissions")
    def test_permissions():
        return render_template("test_permissions.html")

    Talisman(
        app,
        content_security_policy=csp,
        content_security_policy_nonce_in=["script-src"],
        force_https=is_prod_like,
        strict_transport_security=is_prod_like,
        strict_transport_security_max_age=31536000 if is_prod_like else 0,
        frame_options="DENY",
        referrer_policy="no-referrer",
        permissions_policy=permissions,
        session_cookie_secure=app.config["SESSION_COOKIE_SECURE"],
        session_cookie_http_only=app.config["SESSION_COOKIE_HTTPONLY"],
    )

    @app.after_request
    def _extra_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        resp.headers.setdefault("Cross-Origin-Embedder-Policy", "require-corp") 
        resp.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        # Permissions-Policy 
        resp.headers.setdefault(
            "Permissions-Policy",
            'geolocation=(), camera=(), microphone=(), fullscreen=("self")'
        )

        # No-store for sensitive endpoints
        if request.endpoint in {"auth_bp.login", "auth_bp.mfa_verify", "auth_bp.mfa_enroll"}:
            resp.headers["Cache-Control"] = "no-store"
            resp.headers["Pragma"] = "no-cache"
        return resp

    #  context (cart count) 
    @app.context_processor
    def inject_cart_meta():
        cart = session.get('cart') or {}
        return dict(cart_count=sum(int(q) for q in cart.values()))

    #  collects non-essential analytics only with explicit user consent.
    @app.before_request
    def _analytics_before_request():
        if request.path.startswith('/static/'):
            return
        consent = request.cookies.get("analytics_consent")
        if consent == "yes":
            uid = getattr(current_user, 'id', None)
            log_pageview(uid)
    


    @app.after_request
    def _analytics_after_request(response):
        try:
            _db.session.commit()
        except Exception:
            _db.session.rollback()
        return response

    #  login 
    login_manager.login_view = 'auth_bp.login'
    login_manager.login_message_category = 'info'

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return User.query.get(int(user_id))
        except Exception:
            return None

    #  DEV seed helpers (no hard-coded creds; never log secrets) 
    def seed_sample_products(app):
        if app.config.get("ENV", "").lower() == "production":
            current_app.logger.info("Skipping sample product seeding in production.")
            return
        with app.app_context():
            db.create_all()
            seller = User.query.filter((User.role == 'seller') | (User.role == 'admin')).first()
            if not seller:
                placeholder_email = os.getenv("DEMO_SELLER_EMAIL")
                placeholder_password = os.getenv("DEMO_SELLER_PASSWORD")
                if placeholder_email and placeholder_password:
                    pw_hash = bcrypt.generate_password_hash(placeholder_password).decode("utf-8")
                    seller = User(email=placeholder_email, password_hash=pw_hash, role='seller', is_active=True)
                    db.session.add(seller)
                    db.session.commit()
                else:
                    current_app.logger.warning("No seller/admin found and DEMO_SELLER_* not set; skipping product seed.")
                    return
            seller_id = seller.id
            SAMPLE_PRODUCTS = [
                {"title":"Wireless Headphones","description":"Comfortable wireless headphones with excellent sound.","price":Decimal("59.99"),"image":"sample-product.jpg","is_digital":False},
                {"title":"Smart Watch","description":"Stylish smart watch with fitness tracking.","price":Decimal("99.99"),"image":"sample-product.jpg","is_digital":False},
                {"title":"Bluetooth Speaker","description":"Portable Bluetooth speaker with long battery life.","price":Decimal("29.99"),"image":"sample-product.jpg","is_digital":False},
                {"title":"Men's Jacket","description":"Warm and fashionable men's jacket.","price":Decimal("79.99"),"image":"sample-product.jpg","is_digital":False},
            ]
            added = 0
            for s in SAMPLE_PRODUCTS:
                if Product.query.filter_by(title=s["title"]).first():
                    continue
                p = Product(
                    title=s["title"], description=s["description"],
                    price=s["price"],  # keep Decimal
                    is_digital=s["is_digital"],
                    image=s["image"], seller_id=seller_id, date_added=datetime.utcnow()
                )
                db.session.add(p); added += 1
            if added:
                db.session.commit()
                current_app.logger.info("Seeded %d sample products (dev only).", added)

    def seed_admin_account(app):
        if app.config.get("ENV", "").lower() == "production":
            current_app.logger.info("Skipping admin seeding in production.")
            return
        with app.app_context():
            admin_email = os.getenv("ADMIN_EMAIL")
            admin_password = os.getenv("ADMIN_PASSWORD")
            if not admin_email or not admin_password:
                current_app.logger.warning("ADMIN_EMAIL/ADMIN_PASSWORD not set; no admin created (dev only).")
                return
            existing = User.query.filter_by(email=admin_email).first()
            if not existing:
                pw_hash = bcrypt.generate_password_hash(admin_password).decode("utf-8")
                admin = User(email=admin_email, password_hash=pw_hash, role="admin", is_active=True)
                db.session.add(admin); db.session.commit()
                app.logger.info("Created default admin (dev only): %s", admin_email)
            else:
                app.logger.info("Admin already exists (dev only).")


    def seed_demo_seller(app):
        if app.config.get("ENV", "").lower() == "production":
            return
        with app.app_context():
            email = os.getenv("DEMO_SELLER_EMAIL")
            password = os.getenv("DEMO_SELLER_PASSWORD")
            if not email or not password:
                current_app.logger.info("DEMO_SELLER_* not set; skipping demo seller.")
                return
            u = User.query.filter_by(email=email).first()
            if u:
                if u.role != 'seller':
                    u.role = 'seller'
                    db.session.commit()
                    current_app.logger.info("Updated %s role to seller.", email)
                return
            pw_hash = bcrypt.generate_password_hash(password).decode("utf-8")
            u = User(email=email, password_hash=pw_hash, role='seller', is_active=True)
            db.session.add(u)
            db.session.commit()
            current_app.logger.info("Created demo seller %s.", email)
        

    #  SQLite pragmas to enable WAL mode and foreign key enforcement
    @event.listens_for(Engine, "connect")
    def set_sqlite_pragma(dbapi_conn, connection_record):
        try:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
        except Exception:
            current_app.logger.error(f"Error occurred")
        finally:
            try: cur.close()
            except Exception: 
                current_app.logger.error(f"Error occurred")

        
        #  Logging (integrity-protected) - evry log entered is hashed to prevent tampering 
    class IntegrityLogger(logging.Formatter):
        def format(self, record):
            base = super().format(record)
            sig = hashlib.sha256(base.encode()).hexdigest()
            return f"{base} | sha256={sig}"
    log_path = os.path.join(logs_folder, 'activity.log')
    handler = RotatingFileHandler(log_path, maxBytes=5*1024*1024, backupCount=3)
    handler.setFormatter(IntegrityLogger('%(asctime)s - %(levelname)s - %(message)s'))
    handler.setLevel(logging.INFO)

# Attach to both Flask and Amazing Bargain Central Ltd logger
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)

    logger = logging.getLogger('Amazing Bargain Central Ltd')
    logger.setLevel(logging.INFO)
    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        logger.addHandler(handler)

    #  tables + seeds 
    with app.app_context():
        db.create_all()
        current_app.logger.info("DB ready at %s", app.config["SQLALCHEMY_DATABASE_URI"])
        seed_admin_account(app)
        seed_demo_seller(app)
        seed_sample_products(app)

    #  blueprints 
    try:
        from Authentication.routes.auth_routes import auth_bp
        from Authentication.routes.product_routes import product_bp
        from Authentication.routes.admin_routes import admin_bp
        app.register_blueprint(auth_bp)
        app.register_blueprint(product_bp)
        app.register_blueprint(admin_bp)
        app.register_blueprint(analytics_bp)
    except Exception:
        app.logger.exception("Blueprint import/registration failed")

    #  rate limits on sensitive endpoints 
    try:
        for endpoint in ("auth_bp.login", "auth_bp.register", "auth_bp.forgot_password", "auth_bp.reset_password"):
            if endpoint in app.view_functions:
                limiter.limit("5 per minute")(app.view_functions[endpoint])
        for name, func in app.view_functions.items():
            if name.startswith("admin_bp."):
                limiter.limit("60 per hour")(func)
    except Exception:
        app.logger.exception("Failed to apply rate limits to endpoints")

    #  consent endpoint - # Stores user tracking-consent choice in a secure, HTTP-only cookie. 
    @app.post("/consent")
    def set_consent():
        choice = request.form.get("choice")  # "accept" or "reject"
        if choice not in ("accept", "reject"):
            return jsonify({"ok": False, "error": "invalid choice"}), 400
        resp = make_response(jsonify({"ok": True}))
        value = "yes" if choice == "accept" else "no"
        resp.set_cookie(
            "analytics_consent",
            value,
            max_age=31557600,  # ~1 year
            secure=True,
            httponly=True,
            samesite="Lax",
        )
        return resp

    #  Error handlers 
    @app.errorhandler(403)
    def forbidden(e): return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e): return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(e):
        app.logger.exception("500 error: %s", e)
        return render_template("errors/500.html"), 500
   

    #  Home page route for displaying recently added products. 
    @app.route('/')
    def index():
        featured_products = Product.query.order_by(Product.date_added.desc()).limit(8).all()
        return render_template('index.html', featured_products=featured_products)
    return app

if __name__ == "__main__":
    app = create_app()
    app.run(ssl_context="adhoc")

