# utils/file_uploads.py - validates magic bytes, strips metadata, and re-encodes uploads to prevent malicious files.
import imghdr, os, uuid
from PIL import Image, UnidentifiedImageError
from flask import current_app

ALLOWED_EXTS = {"jpg", "jpeg", "png", "gif"} 
ALLOWED_IMGHDR = {"jpeg", "png", "gif"}

def allowed_image(filename, stream) -> bool:
    # extension check
    ext = (os.path.splitext(filename)[1] or "").lower().lstrip(".")
    if ext not in ALLOWED_EXTS:
        return False
    # magic check
    head = stream.read(512)
    stream.seek(0)
    kind = imghdr.what(None, head)
    if kind not in ALLOWED_IMGHDR:
        return False
    return True

def save_upload(file_storage) -> str:
    # open + re-encode to strip metadata
    try:
        img = Image.open(file_storage.stream)
        img.verify()  # quick check
    except (UnidentifiedImageError, OSError):
        raise ValueError("Invalid image content")

    file_storage.stream.seek(0)
    img = Image.open(file_storage.stream).convert("RGB")

    # choose safe name
    fname = f"{uuid.uuid4().hex}.jpg"
    upload_dir = current_app.config.get("UPLOAD_FOLDER", "static/uploads")
    os.makedirs(upload_dir, exist_ok=True)
    out_path = os.path.join(upload_dir, fname)

    # recompress & strip EXIF
    img.save(out_path, format="JPEG", quality=88, optimize=True)

    return fname
