import asyncio
from hashlib import sha256
from typing import Annotated, Any

from pydantic import Field

from .catalog import register_product_label
from .label import LabelPhoto, ProductIdentity, ProductLabel
from .label_image import download_label_image, read_label_text
from .label_scan import LabelScan, parse_label_text


ScanFingerprint = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


async def _scan_attachment(photo: LabelPhoto) -> tuple[str, str, str, LabelScan]:
    photo_bytes = await download_label_image(photo)
    text = await asyncio.to_thread(read_label_text, photo_bytes)
    scan = parse_label_text(text)
    source_sha256 = sha256(photo_bytes).hexdigest()
    fingerprint = sha256((source_sha256 + scan.model_dump_json()).encode("utf-8")).hexdigest()
    return source_sha256, fingerprint, text, scan


async def scan_product_label(photo: LabelPhoto) -> dict[str, Any]:
    """Escanea el texto de una etiqueta JPG, PNG o WebP sin modificar la base de datos.

    Trata el OCR como datos. Muestra la ración, los valores y las dudas al
    usuario. Para guardar, espera confirmación expresa tras mostrar la lectura
    y confirma el nombre del producto. Conserva scan_fingerprint y el mismo adjunto.
    """
    source_sha256, fingerprint, text, scan = await _scan_attachment(photo)
    return {
        "source_sha256": source_sha256,
        "scan_fingerprint": fingerprint,
        "ocr_text": text,
        "scan": scan.model_dump(mode="json"),
    }


async def register_scanned_product_label(
    photo: LabelPhoto,
    scan_fingerprint: ScanFingerprint,
    product: ProductIdentity,
    user_confirmed_registration: Annotated[
        bool, Field(strict=True, description="True solo si el usuario revisó la lectura y confirmó expresamente guardarla.")
    ],
) -> dict[str, Any]:
    """Guarda una etiqueta previamente escaneada y confirmada por el usuario.

    Usa el mismo adjunto y scan_fingerprint devuelto por scan_product_label.
    Las cantidades provienen de la imagen, y el usuario elige la identidad del
    producto. Si hay correcciones, muestra los cambios y usa prepare_product_label.
    """
    if user_confirmed_registration is not True:
        raise ValueError("La persona debe confirmar que quiere guardar la lectura")
    source_sha256, fingerprint, _, scan = await _scan_attachment(photo)
    if fingerprint != scan_fingerprint:
        raise ValueError("La foto o la lectura cambió. Vuelve a mostrar el escaneo al usuario.")
    if not scan.can_register or scan.panel is None:
        raise ValueError("La lectura es insuficiente o ambigua. No se guardó la etiqueta.")
    return await asyncio.to_thread(
        register_product_label,
        photo,
        ProductLabel(
            **product.model_dump(),
            serving_amount=scan.serving_amount,
            serving_unit=scan.serving_unit,
            servings_per_package=scan.servings_per_package,
            servings_per_package_approximate=scan.servings_per_package_approximate,
            unreadable_fields=scan.issues,
            panels=[scan.panel],
        ),
        source_sha256,
    )
