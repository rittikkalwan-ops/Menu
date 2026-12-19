"""Dependency-light QR rendering (reportlab's pure-Python encoder -> PNG via Pillow, or SVG)."""
import io
from PIL import Image
from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel


def matrix(text):
    q = QRCode(None, QRErrorCorrectLevel.H)  # H = ~30% damage tolerance
    q.addData(text)
    q.make()
    n = q.getModuleCount()
    return [[bool(q.isDark(r, c)) for c in range(n)] for r in range(n)]


def png(text, target=1200, quiet=4):
    m = matrix(text); n = len(m); scale = max(1, target // (n + 2 * quiet))
    size = (n + 2 * quiet) * scale
    im = Image.new("1", (size, size), 1)
    px = im.load()
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                for y in range(scale):
                    for x in range(scale):
                        px[(c + quiet) * scale + x, (r + quiet) * scale + y] = 0
    buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()


def svg(text, quiet=4):
    m = matrix(text); n = len(m); s = n + 2 * quiet
    d = "".join(f"M{c + quiet},{r + quiet}h1v1h-1z" for r in range(n) for c in range(n) if m[r][c])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s} {s}" shape-rendering="crispEdges">'
            f'<rect width="{s}" height="{s}" fill="#fff"/><path d="{d}" fill="#000"/></svg>')
