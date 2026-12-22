"""PWM (Amendment) Rules 2025 QR Traceability Payload & Image Generator."""
import base64
import io
import json
from typing import Dict
import qrcode


def build_qr_payload(
    brand_epr_id: str,
    commodity_name: str,
    structure_code: str,
    cpcb_category: str,
    is_14534_code: str,
    fssai_simulant: str,
    storage_guidance: str,
    disposal_instruction: str,
    migration_cert_ref: str = "FSSAI-IS9845-2025-BATCH-01",
) -> Dict[str, str]:
    """Build structured JSON Digital Link payload compliant with PWM Amendment Rules 2025."""
    payload = {
        "schema": "IN-CPCB-PWM-2025-v1",
        "pibo_epr_id": brand_epr_id,
        "commodity": commodity_name,
        "structure_code": structure_code,
        "cpcb_category": cpcb_category,
        "is_14534": is_14534_code,
        "fssai_migration_cert": migration_cert_ref,
        "is_9845_simulant": fssai_simulant,
        "storage": storage_guidance,
        "disposal": disposal_instruction,
    }
    encoded = json.dumps(payload, separators=(",", ":"))
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(encoded)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64_png = base64.b64encode(buf.getvalue()).decode("ascii")
    return {
        "payload_json": encoded,
        "qr_image_data_uri": f"data:image/png;base64,{b64_png}",
    }
