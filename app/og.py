"""Share previews: one 1200 x 630 picture per listing, business, profile and group, for Facebook, LinkedIn, WhatsApp, X and others.

The picture shows the item's own photo (or the town art of its place) with its title, price or trade, city and the Econarca mark.
Pictures are drawn once and kept on disk; a new one is drawn when the title, price, city or photo change."""
import hashlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import media

W, H = 1200, 630
DIR = media.MEDIA / "og"
STATIC = Path(__file__).parent / "static"
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
PARCH, INK, TERRA, MUTE = (251, 246, 236), (43, 42, 51), (200, 85, 61), (110, 104, 96)


def _font(i, size):
    try:
        return ImageFont.truetype(FONTS[i], size)
    except OSError:
        return ImageFont.load_default()


def _wrap(d, text, f, width, lines):
    words, out, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            out.append(cur)
            cur = w
        if len(out) == lines:
            break
    if len(out) < lines and cur:
        out.append(cur)
    if len(out) == lines and " ".join(out) != " ".join(words):
        while out[-1] and d.textlength(out[-1] + "...", font=f) > width:
            out[-1] = out[-1][:-1]
        out[-1] = out[-1].rstrip() + "..."
    return [x for x in out if x]


def _photo(key, art):
    try:
        if key:
            return Image.open(media.MEDIA / f"{key}-l.webp").convert("RGB")
    except OSError:
        pass
    try:
        return Image.open(STATIC / "town" / f"{art}-960.webp").convert("RGB")
    except OSError:
        return Image.new("RGB", (600, 630), (230, 241, 250))


def card(kind, ident, title, line1="", line2="", photo="", art="town"):
    """Path of the preview picture, drawn now if it does not exist yet."""
    sig = hashlib.sha1("|".join(map(str, (kind, ident, title, line1, line2, photo, art, 2))).encode()).hexdigest()[:12]
    path = DIR / f"{kind}-{ident}-{sig}.jpg"
    if path.exists():
        return path
    DIR.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (W, H), PARCH)
    pic = ImageOps.fit(_photo(photo, art), (560, H))
    im.paste(pic, (W - 560, 0))
    fade = Image.new("L", (80, H))
    for x in range(80):
        ImageDraw.Draw(fade).line([(x, 0), (x, H)], fill=int(255 * (1 - x / 80)))
    im.paste(Image.new("RGB", (80, H), PARCH), (W - 560, 0), fade)
    d = ImageDraw.Draw(im)
    d.text((60, 52), "Econarca", font=_font(0, 38), fill=INK)
    d.rounded_rectangle([60, 104, 132, 110], radius=3, fill=TERRA)
    y = 150
    ft = _font(0, 54)
    for ln in _wrap(d, title or "Econarca", ft, 560, 3):
        d.text((60, y), ln, font=ft, fill=INK)
        y += 66
    y += 18
    if line1:
        for ln in _wrap(d, line1, _font(2, 34), 560, 1):
            d.text((60, y), ln, font=_font(2, 34), fill=TERRA)
            y += 46
    if line2:
        for ln in _wrap(d, line2, _font(1, 28), 560, 2):
            d.text((60, y), ln, font=_font(1, 28), fill=MUTE)
            y += 38
    d.text((60, H - 70), "econarca.com", font=_font(2, 28), fill=INK)
    for old in DIR.glob(f"{kind}-{ident}-*.jpg"):
        old.unlink(missing_ok=True)
    im.save(path, "JPEG", quality=86, optimize=True)
    return path