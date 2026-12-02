"""Verified typing certificate ID signing, verification, and PNG rendering."""

from io import BytesIO
import hashlib
import hmac
import secrets
from PIL import Image, ImageDraw, ImageFont
import qrcode

from app.config import settings


def generate_verification_id() -> str:
    """Generate a short random code paired with an HMAC-SHA256 signature."""
    rand_hex = secrets.token_hex(4).upper()
    sig = (
        hmac.new(
            settings.secret_key.encode("utf-8"),
            rand_hex.encode("utf-8"),
            hashlib.sha256,
        )
        .hexdigest()[:10]
        .upper()
    )
    return f"KV-{rand_hex}-{sig}"


def verify_verification_id_signature(verification_id: str) -> bool:
    """Return True if `verification_id` matches the KV-<8hex>-<10hex> HMAC signature."""
    parts = str(verification_id or "").strip().split("-")
    if len(parts) != 3 or parts[0] != "KV":
        return False
    rand_hex, provided_sig = parts[1], parts[2]
    if len(rand_hex) != 8 or len(provided_sig) != 10:
        return False
    expected_sig = (
        hmac.new(
            settings.secret_key.encode("utf-8"),
            rand_hex.encode("utf-8"),
            hashlib.sha256,
        )
        .hexdigest()[:10]
        .upper()
    )
    return hmac.compare_digest(provided_sig.upper(), expected_sig)


def _font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Load a crisp font at the requested size using Pillow's built-in scalable font."""
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def render_certificate_png(
    display_name: str,
    wpm: float,
    accuracy: float,
    mode_label: str,
    duration: int,
    date_str: str,
    verification_id: str,
    verify_url: str,
) -> bytes:
    """Render a 1200x675 black + neon lime green certificate PNG with embedded QR code."""
    width, height = 1200, 675
    bg = (10, 10, 10)
    surface = (20, 20, 20)
    border = (38, 38, 38)
    neon = (198, 255, 26)
    white = (245, 245, 245)
    muted = (138, 138, 138)

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    # Outer & inner card
    draw.rounded_rectangle([32, 32, width - 32, height - 32], radius=24, fill=surface, outline=border, width=2)
    draw.rounded_rectangle([42, 42, width - 42, height - 42], radius=18, outline=neon, width=2)

    # Logo mark
    draw.rounded_rectangle([76, 74, 122, 120], radius=10, fill=neon)
    draw.text((90, 81), "K", fill=bg, font=_font(28))
    draw.text((138, 82), "KEYVORA", fill=white, font=_font(26))

    # Verified pill top-right
    draw.rounded_rectangle([width - 270, 76, width - 76, 114], radius=19, fill=(28, 36, 12), outline=neon, width=1)
    draw.text((width - 246, 85), "VERIFIED RESULT", fill=neon, font=_font(16))

    # Heading
    draw.text((76, 152), "CERTIFICATE OF TYPING SPEED", fill=neon, font=_font(36))
    draw.text((76, 204), "THIS CERTIFIES THAT", fill=muted, font=_font(16))

    # Recipient name
    safe_name = (display_name or "Keyvora Typist")[:34]
    draw.text((76, 232), safe_name, fill=white, font=_font(44))

    # Big neon WPM
    draw.text((76, 320), f"{round(wpm)}", fill=neon, font=_font(104))
    draw.text((290, 376), "WPM", fill=white, font=_font(32))

    # Stats row
    stats_y = 468
    cols = [
        ("ACCURACY", f"{accuracy:.1f}%"),
        ("MODE / LEVEL", mode_label.upper()[:18]),
        ("DURATION", f"{duration}s"),
        ("DATE", date_str),
    ]
    x_pos = 76
    for label, val in cols:
        draw.text((x_pos, stats_y), label, fill=muted, font=_font(14))
        draw.text((x_pos, stats_y + 22), val, fill=white, font=_font(24))
        x_pos += 205

    # Footer verification ID
    draw.text((76, 568), f"VERIFICATION ID: {verification_id}", fill=muted, font=_font(16))
    draw.text((76, 594), verify_url[:68], fill=muted, font=_font(14))

    # QR Code on bottom-right
    qr = qrcode.QRCode(version=None, box_size=5, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#c6ff1a", back_color="#0a0a0a").convert("RGB")
    qr_size = 190
    qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.NEAREST)
    qr_x = width - 76 - qr_size
    qr_y = height - 76 - qr_size
    draw.rounded_rectangle(
        [qr_x - 10, qr_y - 10, qr_x + qr_size + 10, qr_y + qr_size + 10],
        radius=12,
        fill=bg,
        outline=neon,
        width=2,
    )
    img.paste(qr_img, (qr_x, qr_y))

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
