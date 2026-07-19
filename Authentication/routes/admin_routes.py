# Authentication/routes/admin_routes.py
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import current_user
from models import db, User, Product, AuditLog
from utils.security import role_required
from forms import ProductForm
from utils.file_uploads import allowed_image, save_upload
import os

admin_bp = Blueprint('admin_bp', __name__, url_prefix='/admin')

# Dashboard
@admin_bp.route('/')
@role_required('admin')


def audit(action, target_type=None, target_id=None):
    try:
        ip = request.headers.get("X-Forwarded-For", request.remote_addr)
        ua = request.headers.get("User-Agent", "")
        db.session.add(AuditLog(
            actor_id=getattr(current_user, "id", None),
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=ip,
            user_agent=ua[:255]
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()


# in toggle_user:
    audit("admin.toggle_user", "user", ua.id)

# in set_user_role:
    audit("admin.set_user_role", "user", ua.id)

# in create_product:
    audit("admin.create_product", "product", ip.id)

# in edit_product:
    audit("admin.edit_product", "product", ip.id)

# in delete_product:
    audit("admin.delete_product", "product", ip.id)

def admin_index():
    user_count = User.query.count()
    product_count = Product.query.count()
    return render_template('admin/index.html', user_count=user_count, product_count=product_count)

#  Users: list/manage 
@admin_bp.route('/users')
@role_required('admin')
def users():
    q = (request.args.get('q') or '').strip()
    page = max(1, int(request.args.get('page', 1)))
    per_page = 20

    query = User.query.order_by(User.date_created.desc())
    if q:
        query = query.filter(User.email.ilike(f"%{q}%"))

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    users = pagination.items

    return render_template('admin/users.html', users=users, q=q, pagination=pagination)

@admin_bp.route('/user/<int:user_id>/toggle', methods=['POST'])
@role_required('admin')
def toggle_user(user_id):
    u = User.query.get_or_404(user_id)
    if u.id == current_user.id:
        flash("You can't deactivate yourself.", "warning")
        return redirect(url_for('admin_bp.users'))
    u.is_active = not u.is_active
    db.session.commit()
    flash(f"User {'activated' if u.is_active else 'deactivated'}.", "success")
    return redirect(url_for('admin_bp.users'))

@admin_bp.route('/user/<int:user_id>/set-role', methods=['POST'])
@role_required('admin')
def set_user_role(user_id):
    u = User.query.get_or_404(user_id)
    role = (request.form.get('role') or '').strip().lower()
    if role not in ('buyer', 'seller', 'admin'):
        flash("Invalid role.", "danger")
        return redirect(url_for('admin_bp.users'))
    if u.id == current_user.id and role != 'admin':
        flash("You can't demote yourself.", "warning")
        return redirect(url_for('admin_bp.users'))
    u.role = role
    db.session.commit()
    flash("Role updated.", "success")
    return redirect(url_for('admin_bp.users'))

# Products: list/manage (admin) 
@admin_bp.route('/products')
@role_required('admin')
def products():
    q = (request.args.get('q') or '').strip()
    qry = Product.query
    if q:
        qry = qry.filter((Product.title.ilike(f'%{q}%')) | (Product.description.ilike(f'%{q}%')))
    products = qry.order_by(Product.date_added.desc()).all()
    return render_template('admin/products.html', products=products, q=q)

@admin_bp.route('/products/create', methods=['GET','POST'])
@role_required('admin')
def create_product():
    form = ProductForm()
    if form.validate_on_submit():
        p = Product(
            title=form.title.data,
            description=form.description.data,
            price=float(form.price.data),
            is_digital=form.is_digital.data,
            image=None,
            seller_id=current_user.id  
        )
        img = request.files.get('image')
        if img and img.filename:
            if not allowed_image(img.filename, img.stream):
                flash("Invalid image.", "danger")
                return redirect(url_for('admin_bp.create_product'))
            p.image = save_upload(img)

        db.session.add(p)
        db.session.commit()
        flash("Product created.", "success")
        return redirect(url_for('admin_bp.products'))
    return render_template('admin/product_form.html', form=form, mode='create')

@admin_bp.route('/products/<int:product_id>/edit', methods=['GET','POST'])
@role_required('admin')
def edit_product(product_id):
    p = Product.query.get_or_404(product_id)
    form = ProductForm(obj=p)
    if form.validate_on_submit():
        p.title = form.title.data
        p.description = form.description.data
        p.price = float(form.price.data)
        p.is_digital = form.is_digital.data

        img = request.files.get('image')
        if img and img.filename:
            if not allowed_image(img.filename, img.stream):
                flash("Invalid image.", "danger")
                return redirect(url_for('admin_bp.edit_product', product_id=product_id))
            p.image = save_upload(img)

        db.session.commit()
        flash("Product updated.", "success")
        return redirect(url_for('admin_bp.products'))
    return render_template('admin/product_form.html', form=form, mode='edit', product=p)

@admin_bp.route('/products/<int:product_id>/delete', methods=['POST'])
@role_required('admin')
def delete_product(product_id):
    p = Product.query.get_or_404(product_id)
    # Remove file (use configured UPLOAD_FOLDER)
    if p.image:
        try:
            os.remove(os.path.join(current_app.config.get('UPLOAD_FOLDER', 'static/uploads'), p.image))
        except Exception:
            current_app.logger.exception("Failed to remove product image on delete")
    db.session.delete(p)
    db.session.commit()
    flash("Product deleted.", "success")
    return redirect(url_for('admin_bp.products'))


