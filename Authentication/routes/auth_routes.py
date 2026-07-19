# Authentication/routes/auth_routes.py
import io, base64, os, secrets, hashlib, time
import re
from decimal import Decimal, ROUND_HALF_UP
import pyotp, qrcode
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, session, send_file, abort
from flask_login import login_user, logout_user, login_required, current_user
from flask_limiter.util import get_remote_address
from models import db, User, Transaction, Product, Order
from forms import LoginForm, RegisterForm
from app import bcrypt
from utils.extensions import limiter
from utils.security import safe_next, SLEEP_SECONDS
# ---- Forms (quick/lightweight) ----
from wtforms import StringField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Length
from flask_wtf import FlaskForm
from urllib.parse import urlparse
from cryptography.fernet import Fernet
import json

def _get_fernet():
    key = current_app.config.get("DB_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("Missing DB_ENCRYPTION_KEY in app config.")
    return Fernet(key.encode())

def _encrypt_recovery_codes(codes: list[str]) -> str:
    # Encrypt list of recovery codes into a Fernet token string.
    f = _get_fernet()
    data = json.dumps(codes).encode()
    return f.encrypt(data).decode()

def _decrypt_recovery_codes(token: str) -> list[str]:
    # Decrypt Fernet token into a list of codes.
    try:
        f = _get_fernet()
        return json.loads(f.decrypt(token.encode()).decode())
    except Exception:
        # Fallback for hashed format
        lines = [l.strip() for l in token.splitlines() if l.strip()]
        return lines


def _normalize_next(next_param: str) -> str:
    #    Make 'next' safe and practical:
    # - Restrict to same-origin relative paths.

    nxt = safe_next(next_param) or url_for('auth_bp.profile')

    # Disallow absolute/foreign URLs 
    if urlparse(nxt).netloc:
        return url_for('auth_bp.profile')

    try:
        if re.search(r"^/products/\d+/cart-add\b", nxt):
            return url_for('product_bp.view_cart')
    except Exception:
        current_app.logger.error(f"Error occurred")

    return nxt


def _gen_recovery_codes(n=10):
    # return list of recovery codes
    return [secrets.token_hex(4) for _ in range(n)]

def _hash_code(c):
    return hashlib.sha256(c.encode("utf-8")).hexdigest()

def _verify_hashed(code_input, hashed_list):
    h = _hash_code(code_input.strip())
    return h in set(hashed_list)

def _make_qr_data_uri(text):
    img = qrcode.make(text)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"

class MFAEnrollForm(FlaskForm):
    code = StringField("6-digit code", validators=[DataRequired(), Length(min=6, max=6)])
    remember = BooleanField("Remember this device for future logins")
    submit = SubmitField("Enable MFA")

class MFAVerifyForm(FlaskForm):
    code = StringField("6-digit code or recovery code", validators=[DataRequired(), Length(min=6, max=32)])
    remember = BooleanField("Remember this device for this browser")
    submit = SubmitField("Verify")

#  Helper for remember device
def _remember_device(resp, days: int):
    resp.set_cookie("mfa_trusted", "1", max_age=60*60*24*days, secure=True, samesite="Lax", httponly=True)

def _device_remembered():
    return request.cookies.get("mfa_trusted") == "1"


auth_bp = Blueprint('auth_bp', __name__, url_prefix='/auth', template_folder='../templates')

#  Money helpers 
TWOPL = Decimal("0.01")

def to_money(x) -> Decimal:
    #  Convert numeric/string to Decimal with 2dp (ROUND_HALF_UP)
    if isinstance(x, Decimal):
        d = x
    else:
        d = Decimal(str(x))
    return d.quantize(TWOPL, rounding=ROUND_HALF_UP)


def _name_from_email(email: str) -> str:
    local = (email or "").split("@")[0]
    local = re.sub(r'[\.\_\-]+', ' ', local).strip()
    return local.title() or "User"

# Use email as the rate-limit key, falling back to client IP if missing.
def username_or_ip_key():
    """Per-username limiter key (fallback to IP)."""
    email = (request.form.get("email") or "").lower().strip()
    return email if email else get_remote_address()


# Sign up
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()

        # Prevent duplicates
        if User.query.filter_by(email=email).first():
            flash("An account with that email already exists. Please sign in.", "warning")
            return redirect(url_for('auth_bp.login'))

        hashed = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        u = User(
            email=email,
            password_hash=hashed,
            # Give the user a readable default display_name
            role='buyer',
            is_active=True,
        )
        db.session.add(u)
        db.session.commit()
        flash('Account created. Please sign in.', 'success')
        return redirect(url_for('auth_bp.login'))

    if request.method == "POST":
        flash('Please correct the highlighted errors.', 'danger')
    return render_template('auth/register.html', form=form)


# Login / Logout
@auth_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10/minute", methods=["POST"])                               # per-IP
@limiter.limit("5/minute", key_func=username_or_ip_key, methods=["POST"])   # per-username
def login():
    raw_next = (request.args.get('next') or request.form.get('next') or '').strip()
    next_param = safe_next((request.args.get('next') or request.form.get('next') or '').strip())

    # REdirect to profile
    if current_user.is_authenticated:
        return redirect(next_param or url_for('auth_bp.profile'))
    

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        password = form.password.data
        user = User.query.filter_by(email=email).first()
        time.sleep(SLEEP_SECONDS) # Constant delay to reduce timing oracle for “user exists”

        if not user :
            flash("Invalid email or password.", "danger")
            return render_template('auth/login.html', form=form, next=next_param), 401

        # If admin deactivated the account
        if not user.is_active:
            flash("Your account is deactivated. Please contact support.", "warning")
            return render_template('auth/login.html', form=form, next=next_param), 403

        if not bcrypt.check_password_hash(user.password_hash, password):
            flash("Invalid email or password.", "danger")
            return render_template('auth/login.html', form=form, next=next_param), 401
        
        # after bcrypt check succeeds
        session["pending_uid"] = user.id
        session["pending_remember"] = form.remember.data
        session["post_auth_next"] = next_param or url_for('auth_bp.profile')

# enforce MFA for admins; others if enabled
        if (user.role in ("admin", "seller")) and (not user.mfa_enabled):
            return redirect(url_for('auth_bp.mfa_enroll'))

        if user.mfa_enabled:
            return redirect(url_for('auth_bp.mfa_verify'))

        login_user(user, remember=form.remember.data, fresh=True)
        current_app.logger.info(f"Successful login: {current_user.email} from IP {request.remote_addr}")
        return redirect(next_param or url_for('auth_bp.profile'))

    if request.method == "POST":
        flash("Please correct the highlighted errors.", "danger")
        current_app.logger.warning(f"Failed login attempt for {email} from IP {request.remote_addr}")

    return render_template('auth/login.html', form=form, next=next_param)

#  MFA Enrol (TOTP) 
@auth_bp.route('/mfa/enroll', methods=['GET', 'POST'])
def mfa_enroll():

    uid = session.get("pending_uid")
    if not uid:
        flash("Please sign in first.", "info")
        return redirect(url_for('auth_bp.login'))

    user = User.query.get_or_404(uid)

    
    if user.mfa_enabled:
        return redirect(url_for('auth_bp.mfa_verify'))

    # reuse temp secret between attempts
    secret = session.get("pending_mfa_secret") or pyotp.random_base32()
    session["pending_mfa_secret"] = secret
    issuer = "Amazing Bargain Central Ltd"
    otp_uri = pyotp.totp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=issuer)

    # generate QR as data:image/png;base64 
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(otp_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_data = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    if request.method == "POST":
        code = (request.form.get("code") or "").strip()
        totp = pyotp.TOTP(secret)
        if totp.verify(code, valid_window=1):
            user.mfa_enabled = True
            user.mfa_secret = secret
            # Generate recovery codes (store hashed, will show plaintext ONCE)
            plain_codes = _gen_recovery_codes(10)
            user.mfa_recovery_codes = _encrypt_recovery_codes(plain_codes)
            db.session.commit()

            # show once
            session["mfa_plain_codes_once"] = plain_codes

            remember = session.pop("pending_remember", False)
            next_url = session.pop("post_auth_next", url_for('auth_bp.profile'))
            session.pop("pending_uid", None)
            session.pop("pending_mfa_secret", None)
            login_user(user, remember=remember, fresh=True)

            flash("MFA enabled. Store your recovery codes safely.", "success")
            return redirect(url_for('auth_bp.mfa_recovery_codes', _next=next_url))

        flash("Invalid code. Please try again.", "danger")

    return render_template('auth/mfa_enroll.html',
                           email=user.email,
                           secret=secret,otp_uri=otp_uri,
                           qr_data=qr_data)  # pass the QR image

@auth_bp.get('/mfa/recovery')
@login_required
def mfa_recovery_codes():
    if not current_user.mfa_enabled:
        flash("Enable MFA first.", "warning"); 
        return redirect(url_for('auth_bp.mfa_enroll'))
    # show once if available in session
    plain = session.pop("mfa_plain_codes_once", None)
    next_url = request.args.get("next") or url_for('auth_bp.profile')
    return render_template('auth/mfa_recovery.html', codes=plain, next_url=next_url)

@auth_bp.post('/mfa/recovery/regen')
@login_required
def mfa_regen_codes():
    if not current_user.mfa_enabled:
        flash("Enable MFA first.", "warning"); return redirect(url_for('auth_bp.mfa_enroll'))
    plain = _gen_recovery_codes()
    current_user.mfa_recovery_codes = _encrypt_recovery_codes(plain)
    db.session.commit()
    session["mfa_plain_codes_once"] = plain
    flash("New recovery codes generated. Old ones no longer work.", "success")
    return redirect(url_for('auth_bp.mfa_recovery_codes'))


#  MFA Verify
@auth_bp.route('/mfa/verify', methods=['GET', 'POST'])
def mfa_verify():
    uid = session.get("pending_uid")
    if not uid:
        flash("Please sign in first.", "info")
        return redirect(url_for('auth_bp.login'))

    user = User.query.get_or_404(uid)
    if not user.mfa_enabled:
        return redirect(url_for('auth_bp.mfa_enroll'))

    if request.method == "POST":
        code = (request.form.get("code") or "").strip()
        totp = pyotp.TOTP(user.mfa_secret or "")
        ok = totp.verify(code, valid_window=1)

        # --- Recovery code fallback ---
        if not ok and user.mfa_recovery_codes:
            try:
                # decrypting Fernet-encrypted recovery codes
                recovery_codes = _decrypt_recovery_codes(user.mfa_recovery_codes)
            except Exception:
                recovery_codes = []

            # Legacy fallback: plaintext JSON list (for backward compatibility)
            if not recovery_codes:
                try:
                    recovery_codes = json.loads(user.mfa_recovery_codes) or []
                except Exception:
                    recovery_codes = []

            # Check and burn the recovery code
            if code in recovery_codes:
                recovery_codes.remove(code)
                user.mfa_recovery_codes = _encrypt_recovery_codes(recovery_codes)
                db.session.commit()
                ok = True

        #  Success flow 
        if ok:
            remember = session.pop("pending_remember", False)
            next_url = session.pop("post_auth_next", url_for('auth_bp.profile'))
            session.pop("pending_uid", None)

            login_user(user, remember=remember, fresh=True)
            flash("MFA verified.", "success")
            return redirect(next_url)

        flash("Invalid code. Try again.", "danger")

    return render_template('auth/mfa_verify.html', email=user.email)


@auth_bp.get('/mfa/enroll/start')
@login_required
def mfa_enroll_start():
    # Allow any user to start enrollment from Profile
    session["pending_uid"] = current_user.id
    session["pending_remember"] = False
    session["post_auth_next"] = url_for('auth_bp.profile')
    return redirect(url_for('auth_bp.mfa_enroll'))


#  Disable MFA 
@auth_bp.route('/mfa/disable', methods=['GET','POST'])
@login_required
def mfa_disable():
    if request.method == 'POST':
        pwd = request.form.get('password') or ''
        code = (request.form.get('code') or '').strip()
        rec  = (request.form.get('recovery') or '').strip()

        if not bcrypt.check_password_hash(current_user.password_hash, pwd):
            flash("Password incorrect.", "danger")
            return render_template('auth/mfa_disable.html')

        ok = False
        if current_user.mfa_secret and code:
            totp = pyotp.TOTP(current_user.mfa_secret)
            ok = bool(totp.verify(code, valid_window=1))
        if not ok and rec:
            try:
                recovery_codes = _decrypt_recovery_codes(current_user.mfa_recovery_codes)
            except Exception:
                recovery_codes = []

            if rec in recovery_codes:
                recovery_codes.remove(rec)
                current_user.mfa_recovery_codes = _encrypt_recovery_codes(recovery_codes)
                db.session.commit()
                ok = True

        if not ok:
            flash("Code invalid.", "danger")
            return render_template('auth/mfa_disable.html')

        current_user.mfa_enabled = False
        current_user.mfa_secret = None
        current_user.mfa_recovery_codes = None
        db.session.commit()
        flash("2-Step Verification disabled.", "success")
        return redirect(url_for('auth_bp.profile'))

    return render_template('auth/mfa_disable.html')


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    flash('Logged out', 'info')
    return redirect(url_for('product_bp.view_products'))


#  Profile 
@auth_bp.route('/profile', methods=['GET'])
@login_required
def profile():
    admin_ctx = None

    if current_user.role == 'admin':
        total_users = User.query.count()
        total_products = Product.query.count()
        total_orders = Order.query.count()
        total_tx = Transaction.query.count()

        # Small recent lists 
        recent_users = User.query.order_by(User.date_created.desc()).limit(12).all()
        recent_products = Product.query.order_by(Product.date_added.desc()).limit(12).all()

        admin_ctx = dict(
            totals=dict(users=total_users, products=total_products, orders=total_orders, tx=total_tx),
            users=recent_users,
            products=recent_products
        )

    return render_template(
        'auth/profile.html',
        email=current_user.email,
        display_name=current_user.display_name,
        can_upgrade=(current_user.role == 'buyer'),
        admin_ctx=admin_ctx
    )


#  Mock Seller Upgrade
DUMMY_SELLER_PRICE = to_money(Decimal("9.99"))

@auth_bp.get('/seller/pay')
@login_required
def seller_pay_page():
    # If already seller/admin, no need to pay again
    if getattr(current_user, "role", "buyer") in ("seller", "admin"):
        flash("You are already a seller.", "info")
        return redirect(url_for('auth_bp.profile'))
    return render_template('auth/seller_pay.html', price=DUMMY_SELLER_PRICE)


@auth_bp.post('/seller/complete')
@login_required
def seller_complete_payment():
    # Double-check role
    if getattr(current_user, "role", "buyer") in ("seller", "admin"):
        flash("You are already a seller.", "info")
        return redirect(url_for('auth_bp.profile'))

    try:
        # Record a fake transaction
        tx = Transaction(
            user_id=current_user.id,
            amount=float(DUMMY_SELLER_PRICE),
            kind='seller_subscription',
            reference=f'DUMMY-{int(time.time())}'
        )
        db.session.add(tx)

        # Upgrade role
        current_user.role = 'seller'
        db.session.commit()

        flash("Payment successful — your account is now a Seller (mock).", "success")
        current_app.logger.info("Dummy payment completed; user_id=%s tx_ref=%s", current_user.id, tx.reference)
        return redirect(url_for('auth_bp.profile'))

    except Exception:
        current_app.logger.exception("Failed to complete dummy payment for user %s", current_user.id)
        db.session.rollback()
        flash("There was an error processing your payment. Please try again.", "danger")
        return redirect(url_for('auth_bp.profile'))


@auth_bp.post('/seller/cancel')
@login_required
def seller_cancel_payment():
    flash("Payment cancelled.", "info")
    return redirect(url_for('auth_bp.profile'))


@auth_bp.post('/seller/cancel_subscription')
@login_required
def seller_cancel_subscription():
    #Downgrade from seller back to buyer (mock cancellation).
    if current_user.role != 'seller':
        flash("You are not a seller account.", "info")
        return redirect(url_for('auth_bp.profile'))

    try:
        # make a transaction record for cancelling
        tx = Transaction(
            user_id=current_user.id,
            amount=0.00,
            kind='seller_cancel',
            reference="CANCEL-" + str(int(time.time()))
        )
        db.session.add(tx)

    
        current_user.role = 'buyer'
        db.session.commit()

        flash("Your seller subscription has been cancelled. You are now a Buyer again.", "success")
        current_app.logger.info("User " + str(current_user.id) + " downgraded from seller")
        return redirect(url_for('auth_bp.profile'))

    except Exception:
        # if something fails
        current_app.logger.exception("Failed to downgrade seller"+ str(current_user.id))
        db.session.rollback()
        flash("Something went wrong cancelling your seller account. Please try again.", "danger")
        return redirect(url_for('auth_bp.profile'))
