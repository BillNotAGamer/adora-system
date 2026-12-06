"""Secure server-side image validation, EXIF orientation/stripping, and WebP variant generation."""

from __future__ import annotations

import asyncio
import hashlib
import io
from dataclasses import dataclass
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import Settings, get_settings

VariantKind = Literal["thumbnail", "card", "hero"]

_PROCESSING_SEMAPHORE = asyncio.Semaphore(4)


class MediaValidationError(ValueError):
    """Raised when an uploaded image fails signature, dimension, pixel, or decode safety checks."""

    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class RenderedVariant:
    variant_kind: VariantKind
    mime_type: str
    ext: str
    width: int
    height: int
    byte_size: int
    sha256: str
    data: bytes


@dataclass(frozen=True)
class ProcessedImageBundle:
    original_mime_type: str
    original_ext: str
    original_width: int
    original_height: int
    original_byte_size: int
    original_sha256: str
    original_bytes: bytes
    exif_orientation_applied: bool
    had_alpha: bool
    variants: tuple[RenderedVariant, ...]


def detect_image_signature(raw: bytes) -> tuple[str, str] | None:
    """Strictly verify binary magic bytes; reject SVG, HTML, scripts, GIF, BMP, and polyglots."""
    if len(raw) < 12:
        return None
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg", ".jpg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", ".png"
    return None


def _process_sync(raw: bytes, settings: Settings) -> ProcessedImageBundle:
    max_bytes = settings.media_max_upload_mb * 1024 * 1024
    if not raw or len(raw) > max_bytes:
        raise MediaValidationError(
            f"Media file must be between 1 byte and {settings.media_max_upload_mb} MB",
            status_code=413,
        )

    detected = detect_image_signature(raw)
    if detected is None:
        raise MediaValidationError(
            "Unsupported or unsafe file signature; "
            "only verified JPEG, PNG, and WebP images are permitted",
            status_code=422,
        )
    mime_type, ext = detected

    # Enforce Pillow decompression-bomb guard strictly
    prev_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = settings.media_max_image_pixels
    try:
        try:
            with Image.open(io.BytesIO(raw)) as probe:
                fmt = (probe.format or "").upper()
                if fmt not in {"JPEG", "PNG", "WEBP"}:
                    raise MediaValidationError(
                        f"Decoded format '{fmt or 'unknown'}' is not permitted",
                        status_code=422,
                    )
                if (
                    (fmt == "JPEG" and mime_type != "image/jpeg")
                    or (fmt == "PNG" and mime_type != "image/png")
                    or (fmt == "WEBP" and mime_type != "image/webp")
                ):
                    raise MediaValidationError(
                        "File signature does not match decoded image format",
                        status_code=422,
                    )
                w, h = probe.size
                if w < 1 or h < 1:
                    raise MediaValidationError(
                        "Image dimensions must be positive (at least 1x1 pixel)",
                        status_code=422,
                    )
                if w * h > settings.media_max_image_pixels:
                    raise MediaValidationError(
                        "Image exceeds maximum decoded pixel limit "
                        f"({settings.media_max_image_pixels:,} px)",
                        status_code=422,
                    )
                probe.verify()
        except Image.DecompressionBombError as exc:
            raise MediaValidationError(
                "Image rejected as potential decompression bomb "
                f"(limit {settings.media_max_image_pixels:,} px)",
                status_code=422,
            ) from exc
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise MediaValidationError(
                "Malformed or corrupted image payload cannot be safely decoded",
                status_code=422,
            ) from exc

        try:
            with Image.open(io.BytesIO(raw)) as decoded:
                decoded.load()
                exif = decoded.getexif()
                orientation = int(exif.get(274, 1)) if exif else 1
                oriented = ImageOps.exif_transpose(decoded)
                exif_applied = orientation != 1

                # Re-verify pixel limit after orientation normalization
                norm_w, norm_h = oriented.size
                if norm_w * norm_h > settings.media_max_image_pixels:
                    raise MediaValidationError(
                        "Image exceeds maximum decoded pixel limit "
                        f"({settings.media_max_image_pixels:,} px)",
                        status_code=422,
                    )

                has_alpha = oriented.mode in {"RGBA", "LA", "PA"} or (
                    "transparency" in oriented.info and oriented.mode == "P"
                )
                target_mode = "RGBA" if has_alpha else "RGB"
                clean_image = oriented.convert(target_mode)
                # Strip EXIF, GPS, XMP, IPTC metadata by rebuilding clean pixel buffer
                stripped = Image.frombytes(target_mode, clean_image.size, clean_image.tobytes())

                variant_specs: tuple[tuple[VariantKind, int], ...] = (
                    ("thumbnail", settings.media_thumbnail_width),
                    ("card", settings.media_card_width),
                    ("hero", settings.media_hero_width),
                )
                variants: list[RenderedVariant] = []
                for kind, max_width in variant_specs:
                    if stripped.width > max_width:
                        scale = max_width / float(stripped.width)
                        new_h = max(1, round(stripped.height * scale))
                        resized = stripped.resize(
                            (max_width, new_h), resample=Image.Resampling.LANCZOS
                        )
                    else:
                        resized = stripped.copy()

                    buf = io.BytesIO()
                    resized.save(
                        buf,
                        format="WEBP",
                        quality=settings.media_webp_quality,
                        method=4,
                    )
                    out_bytes = buf.getvalue()
                    variants.append(
                        RenderedVariant(
                            variant_kind=kind,
                            mime_type="image/webp",
                            ext=".webp",
                            width=resized.width,
                            height=resized.height,
                            byte_size=len(out_bytes),
                            sha256=hashlib.sha256(out_bytes).hexdigest(),
                            data=out_bytes,
                        )
                    )
        except MediaValidationError:
            raise
        except Image.DecompressionBombError as exc:
            raise MediaValidationError(
                "Image rejected as potential decompression bomb "
                f"(limit {settings.media_max_image_pixels:,} px)",
                status_code=422,
            ) from exc
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise MediaValidationError(
                "Failed to decode and optimize image safely",
                status_code=422,
            ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_limit

    return ProcessedImageBundle(
        original_mime_type=mime_type,
        original_ext=ext,
        original_width=norm_w,
        original_height=norm_h,
        original_byte_size=len(raw),
        original_sha256=hashlib.sha256(raw).hexdigest(),
        original_bytes=raw,
        exif_orientation_applied=exif_applied,
        had_alpha=has_alpha,
        variants=tuple(variants),
    )


async def process_uploaded_image(
    raw: bytes,
    *,
    settings: Settings | None = None,
) -> ProcessedImageBundle:
    """Validate, orient, strip metadata, and generate WebP variants under bounded concurrency."""
    cfg = settings or get_settings()
    async with _PROCESSING_SEMAPHORE:
        return await asyncio.to_thread(_process_sync, raw, cfg)
