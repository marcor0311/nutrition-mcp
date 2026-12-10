import asyncio
import os
import subprocess
from io import BytesIO

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from .label import LabelPhoto


MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
IMAGE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


def _validate_attachment_url(url: httpx.URL) -> None:
    host = url.host
    if (
        url.scheme != "https"
        or url.port not in (None, 443)
        or url.userinfo
        or not (host in ("chatgpt.com", "oaiusercontent.com") or host.endswith(".oaiusercontent.com"))
    ):
        raise ValueError("Adjunta la foto desde ChatGPT para obtener un enlace válido")


async def download_label_image(photo: LabelPhoto) -> bytes:
    if not photo["file_id"].strip():
        raise ValueError("Adjunta la foto de la etiqueta desde ChatGPT")
    mime_type = photo.get("mime_type", "").lower().split(";", 1)[0].strip()
    if mime_type and mime_type not in IMAGE_MIME_TYPES | {"application/octet-stream"}:
        raise ValueError("Adjunta una imagen JPEG, PNG o WebP")

    data = bytearray()
    try:
        url = httpx.URL(photo["download_url"])
        async with asyncio.timeout(20), httpx.AsyncClient(trust_env=False) as client:
            for _ in range(4):
                _validate_attachment_url(url)
                async with client.stream("GET", url) as response:
                    if response.next_request is not None:
                        url = response.next_request.url
                        continue
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                        data.extend(chunk)
                        if len(data) > MAX_IMAGE_BYTES:
                            raise ValueError("La foto supera el límite de 10 MiB")
                    return bytes(data)
            raise ValueError("La descarga de la foto tiene demasiadas redirecciones")
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL):
        raise ValueError("No se pudo descargar la foto. Vuelve a adjuntarla desde ChatGPT.") from None


def _prepare_label_image(image_bytes: bytes) -> bytes:
    try:
        with Image.open(BytesIO(image_bytes), formats=IMAGE_FORMATS) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("La foto supera el límite de 16 megapíxeles")
            if getattr(image, "is_animated", False):
                raise ValueError("Adjunta una foto fija de la etiqueta")
            image = ImageOps.exif_transpose(image).convert("RGBA")
            white = Image.new("RGBA", image.size, "white")
            white.alpha_composite(image)
            gray = ImageOps.autocontrast(white.convert("L"))
            if max(gray.size) < 1600:
                ratio = 1600 / max(gray.size)
                gray = gray.resize(
                    (max(1, round(gray.width * ratio)), max(1, round(gray.height * ratio))),
                    Image.Resampling.LANCZOS,
                )
            output = BytesIO()
            gray.save(output, format="PNG")
            return output.getvalue()
    except Image.DecompressionBombError:
        raise ValueError("La foto supera el límite de 16 megapíxeles") from None
    except (UnidentifiedImageError, OSError):
        raise ValueError("No se pudo abrir la foto como una imagen JPEG, PNG o WebP") from None


def read_label_text(image_bytes: bytes) -> str:
    prepared = _prepare_label_image(image_bytes)
    try:
        process = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng+spa", "--oem", "1", "--psm", "6"],
            input=prepared,
            capture_output=True,
            timeout=15,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    except FileNotFoundError:
        raise ValueError("El servidor necesita Tesseract para escanear etiquetas") from None
    except subprocess.TimeoutExpired:
        raise ValueError("El escaneo superó el tiempo disponible. Recorta la foto a la etiqueta.") from None
    if process.returncode != 0:
        raise ValueError("Tesseract no pudo leer la etiqueta. Comprueba que tenga los idiomas eng y spa.")
    return process.stdout.decode("utf-8", errors="replace").strip()[:20_000]
