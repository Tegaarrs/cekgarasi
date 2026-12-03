import base64
import hashlib
import io
import json
import logging
import mimetypes
import os
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db

logger = logging.getLogger("cekgarasi.media")

router = APIRouter(tags=["Media"])

MAX_OPTIMIZED_IMAGE_BYTES = 1_500_000  # 1.5 MB threshold
MAX_IMAGE_DIMENSION = 1920
JPEG_QUALITY = 82

IMMUTABLE_CACHE_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
}

BASE_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO_ROOT = os.path.dirname(BASE_BACKEND_DIR)
FRONTEND_UPLOADS_DIR = os.path.join(REPO_ROOT, "frontend", "images", "uploads")


def guess_content_type(filename: str, provided: Optional[str] = None) -> str:
    if provided and provided.strip().lower().startswith("image/"):
        return provided.split(";")[0].strip().lower()
    guessed, _ = mimetypes.guess_type(filename)
    if guessed and guessed.startswith("image/"):
        return guessed
    return "image/jpeg"


def optimize_image_bytes(
    raw_bytes: bytes,
    content_type: Optional[str] = None,
    filename: str = "image.jpg",
    max_bytes: int = MAX_OPTIMIZED_IMAGE_BYTES,
    max_dimension: int = MAX_IMAGE_DIMENSION,
) -> tuple[bytes, str]:
    """
    Keep small images as-is; compress oversized images (> 1.5 MB) to max 1920px JPEG
    so database storage stays compact and never hits MySQL max_allowed_packet.
    """
    resolved_ct = guess_content_type(filename, content_type)
    if not raw_bytes or len(raw_bytes) <= max_bytes:
        return raw_bytes, resolved_ct

    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.width > max_dimension or img.height > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

            if img.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                bg.paste(img, mask=img.split()[-1] if "A" in img.getbands() else None)
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            out = io.BytesIO()
            img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            compressed = out.getvalue()
            if compressed and len(compressed) < len(raw_bytes):
                logger.info(
                    "Gambar '%s' dikompresi: %d KB -> %d KB",
                    filename,
                    len(raw_bytes) // 1024,
                    len(compressed) // 1024,
                )
                return compressed, "image/jpeg"
    except Exception as exc:
        logger.warning("Gagal mengompresi gambar '%s', menggunakan ukuran asli: %s", filename, exc)

    return raw_bytes, resolved_ct


def store_media_asset(
    db: Session,
    filename: str,
    raw_bytes: bytes,
    content_type: Optional[str] = None,
    optimize: bool = True,
    commit: bool = False,
) -> models.MediaAsset:
    """Persist binary media into media_assets table (upsert by filename)."""
    safe_name = os.path.basename((filename or "").strip())
    if not safe_name:
        raise ValueError("Nama file media tidak boleh kosong.")

    final_bytes, final_ct = (
        optimize_image_bytes(raw_bytes, content_type=content_type, filename=safe_name)
        if optimize
        else (raw_bytes, guess_content_type(safe_name, content_type))
    )

    existing = db.query(models.MediaAsset).filter(models.MediaAsset.filename == safe_name).first()
    if existing:
        existing.content_type = final_ct
        existing.size_bytes = len(final_bytes)
        existing.data = final_bytes
        asset = existing
    else:
        asset = models.MediaAsset(
            filename=safe_name,
            content_type=final_ct,
            size_bytes=len(final_bytes),
            data=final_bytes,
        )
        db.add(asset)

    if commit:
        db.commit()
        db.refresh(asset)
    else:
        db.flush()
    return asset


def extract_data_url_to_media(db: Session, data_url: str, prefix: str = "car_img") -> str:
    """Convert a data:image/...;base64,... string into a stored media_assets row and return /api/media/{filename}."""
    raw = (data_url or "").strip()
    if not raw.startswith("data:image/") or "," not in raw:
        return raw

    header, encoded = raw.split(",", 1)
    ct_match = re.match(r"^data:(image/[a-zA-Z0-9.+-]+)", header, flags=re.IGNORECASE)
    content_type = ct_match.group(1).lower() if ct_match else "image/jpeg"
    ext_map = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    ext = ext_map.get(content_type, ".jpg")

    try:
        image_bytes = base64.b64decode(encoded)
    except Exception:
        return raw

    if len(image_bytes) < 32:
        return raw

    digest = hashlib.sha1(image_bytes).hexdigest()[:12]
    filename = f"{prefix}_{digest}{ext}"
    store_media_asset(db, filename=filename, raw_bytes=image_bytes, content_type=content_type, optimize=True, commit=False)
    return f"/api/media/{filename}"


def normalize_car_media_fields(
    db: Session,
    foto_url: Optional[str],
    foto_gallery,
    car_hint: str = "car",
) -> tuple[Optional[str], Optional[list]]:
    """Extract any embedded base64 data URLs from foto_url and foto_gallery into media_assets."""
    clean_url = foto_url
    if isinstance(clean_url, str) and clean_url.strip().startswith("data:image/"):
        clean_url = extract_data_url_to_media(db, clean_url, prefix=f"{car_hint}_main")

    gallery_list = foto_gallery
    if isinstance(gallery_list, str):
        try:
            parsed = json.loads(gallery_list)
            gallery_list = parsed if isinstance(parsed, list) else [gallery_list]
        except Exception:
            gallery_list = [gallery_list] if gallery_list.strip() else []

    if isinstance(gallery_list, list):
        normalized_gallery = []
        for idx, item in enumerate(gallery_list):
            if isinstance(item, str) and item.strip().startswith("data:image/"):
                normalized_gallery.append(
                    extract_data_url_to_media(db, item, prefix=f"{car_hint}_g{idx}")
                )
            else:
                normalized_gallery.append(item)
        gallery_list = normalized_gallery

    return clean_url, gallery_list


def _validate_filename(filename: str) -> str:
    safe_name = os.path.basename(filename)
    if not safe_name or safe_name != filename or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Nama file media tidak valid.")
    return safe_name


def _find_local_upload(safe_name: str) -> Optional[str]:
    if not os.path.isdir(FRONTEND_UPLOADS_DIR):
        return None
    candidate = os.path.realpath(os.path.join(FRONTEND_UPLOADS_DIR, safe_name))
    uploads_root = os.path.realpath(FRONTEND_UPLOADS_DIR)
    if candidate.startswith(uploads_root + os.sep) and os.path.isfile(candidate):
        return candidate
    return None


@router.api_route("/api/media/{filename}", methods=["GET", "HEAD"])
def serve_media_asset(filename: str, db: Session = Depends(get_db)):
    safe_name = _validate_filename(filename)
    asset = db.query(models.MediaAsset).filter(models.MediaAsset.filename == safe_name).first()
    if asset:
        return Response(
            content=asset.data,
            media_type=asset.content_type or guess_content_type(safe_name),
            headers=IMMUTABLE_CACHE_HEADERS,
        )

    local_file = _find_local_upload(safe_name)
    if local_file:
        return FileResponse(local_file, headers=IMMUTABLE_CACHE_HEADERS)

    raise HTTPException(status_code=404, detail=f"Media '{safe_name}' tidak ditemukan.")


@router.api_route("/images/uploads/{filename}", methods=["GET", "HEAD"])
def serve_legacy_upload(filename: str, db: Session = Depends(get_db)):
    """Backward-compatible route for legacy /images/uploads/* URLs backed by DB media_assets."""
    safe_name = _validate_filename(filename)
    asset = db.query(models.MediaAsset).filter(models.MediaAsset.filename == safe_name).first()
    if asset:
        return Response(
            content=asset.data,
            media_type=asset.content_type or guess_content_type(safe_name),
            headers=IMMUTABLE_CACHE_HEADERS,
        )

    local_file = _find_local_upload(safe_name)
    if local_file:
        return FileResponse(local_file, headers=IMMUTABLE_CACHE_HEADERS)

    raise HTTPException(status_code=404, detail=f"Gambar '{safe_name}' tidak ditemukan.")
