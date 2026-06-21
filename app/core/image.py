import io
import logging
from PIL import Image
from app.config import settings

logger = logging.getLogger(__name__)

def compress_image(
    file_bytes: bytes,
    max_dimension: int = settings.IMAGE_MAX_DIMENSION,
    quality: int = 85,
) -> bytes:
    """Resize and compress an image file to JPEG.

    Returns the compressed image bytes.
    """
    try:
        img = Image.open(io.BytesIO(file_bytes))

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            background = Image.new("RGB", img.size, (255, 255, 255))
            mask = img.split()[-1] if img.mode == "RGBA" else None
            background.paste(img, mask=mask)
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")

        width, height = img.size
        if width > max_dimension or height > max_dimension:
            if width > height:
                new_width = max_dimension
                new_height = int(height * (max_dimension / width))
            else:
                new_height = max_dimension
                new_width = int(width * (max_dimension / height))

            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            logger.debug(f"Resized image from {width}x{height} to {new_width}x{new_height}")

        output_buffer = io.BytesIO()
        img.save(output_buffer, format="JPEG", quality=quality, optimize=True)
        return output_buffer.getvalue()

    except Exception as e:
        logger.error(f"Failed to compress image: {e}")
        return file_bytes
