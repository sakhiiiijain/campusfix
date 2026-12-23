import io

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_SIDE = 1600
MAX_PIXELS = 50_000_000


def clean_photo(upload):
    """Decode, rotate, shrink and re-encode an upload as JPEG.

    Re-encoding drops EXIF, so a phone photo cannot leak GPS coordinates, and anything that is
    not really an image never reaches storage.
    """
    if upload.size > settings.MAX_PHOTO_BYTES:
        limit = settings.MAX_PHOTO_BYTES // (1024 * 1024)
        raise ValidationError(f"“{upload.name}” is larger than {limit} MB.")
    try:
        image = Image.open(upload, formats=ALLOWED_FORMATS)
        if image.width * image.height > MAX_PIXELS:
            raise ValidationError(f"“{upload.name}” has too many pixels.")
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ValidationError(f"“{upload.name}” is not a JPEG, PNG or WebP photo.") from exc
    except Image.DecompressionBombError as exc:
        raise ValidationError(f"“{upload.name}” has too many pixels.") from exc
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    clean = Image.new("RGB", image.size)
    clean.paste(image)
    buffer = io.BytesIO()
    clean.save(buffer, "JPEG", quality=82, optimize=True)
    return ContentFile(buffer.getvalue(), name="photo.jpg")


def clean_photos(uploads):
    if len(uploads) > settings.MAX_PHOTOS:
        raise ValidationError(f"Attach at most {settings.MAX_PHOTOS} photos.")
    return [clean_photo(upload) for upload in uploads]
