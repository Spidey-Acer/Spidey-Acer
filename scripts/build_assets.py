#!/usr/bin/env python3
"""Regenerates the 3D SVG artwork used in README.md.

    python3 scripts/build_assets.py

Standard library only, deterministic output. World axes: x runs right, y runs
away from the viewer, z runs up. The visible faces are always the front (-y),
the left side (-x) and the top (+z), so one light works for every picture.
"""
import base64
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets"

# (top, front, side) colours for each material
GREEN = ("#86EFAC", "#22C55E", "#0F7A3A")
LIME = ("#D9F99D", "#A3E635", "#5C8F12")
MINT = ("#F0FDF4", "#BBF7D0", "#6FBF8D")
SLAB = ("#17402A", "#0F2C1D", "#0A1E14")
SOIL = ("#2B5A3C", "#1D4430", "#143323")
EDGE = "#06140D"

FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01111 10000 10000 10000 10000 10000 01111",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "I": "111 010 010 010 010 010 111",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10101 10011 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "@": "01110 10001 10111 10101 10111 10000 01110",
    "&": "01100 10010 10100 01000 10101 10010 01101",
    "-": "000 000 000 111 000 000 000",
    ",": "00 00 00 00 00 01 10",
    ".": "0 0 0 0 0 0 1",
    "\u00b7": "0 0 0 1 0 0 0",
    " ": "000 000 000 000 000 000 000",
}


def n(v):
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def glyphs(text):
    """Yields (column, row-from-top) for each lit pixel."""
    col = 0
    for ch in text:
        rows = FONT[ch].split()
        for r, row in enumerate(rows):
            for c, bit in enumerate(row):
                if bit == "1":
                    yield col + c, r
        col += len(rows[0]) + 1


def text_width(text):
    return sum(len(FONT[ch].split()[0]) + 1 for ch in text) - 1


def flat_text(text, x, y, px, fill):
    d = "".join(f"M{n(x + c * px)} {n(y + r * px)}h{px}v{px}h-{px}z" for c, r in glyphs(text))
    return f'<path fill="{fill}" d="{d}"/>'


class Scene:
    def __init__(self, yaw, pitch, scale, ox, oy):
        a, p = math.radians(yaw), math.radians(pitch)
        self.sa, self.ca, self.sp, self.cp = math.sin(a), math.cos(a), math.sin(p), math.cos(p)
        self.scale, self.ox, self.oy = scale, ox, oy
        self.boxes = []

    def pt(self, x, y, z):
        depth = x * self.sa + y * self.ca
        return (self.ox + (x * self.ca - y * self.sa) * self.scale,
                self.oy - (depth * self.sp + z * self.cp) * self.scale)

    def path(self, pts, close=True):
        s = "M" + "L".join(f"{n(a)} {n(b)}" for a, b in (self.pt(*p) for p in pts))
        return s + ("z" if close else "")

    def poly(self, pts, fill, extra=""):
        return f'<path d="{self.path(pts)}" fill="{fill}"{extra}/>'

    def line(self, pts, extra):
        return f'<path d="{self.path(pts, False)}" fill="none" {extra}/>'

    def box(self, x, y, z, w, d, h, mat):
        self.boxes.append((x, y, z, x + w, y + d, z + h, mat))

    def text(self, text, x, y, z, depth, mat):
        for c, r in glyphs(text):
            self.box(x + c, y, z + 6 - r, 1, depth, 1, mat)

    def _bounds(self, b):
        ps = [self.pt(x, y, z) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]
        xs, ys = [p[0] for p in ps], [p[1] for p in ps]
        return min(xs), min(ys), max(xs), max(ys)

    def flush(self):
        """Draws queued boxes back to front, skipping faces hidden by a neighbour."""
        bs, self.boxes = self.boxes, []
        e = 1e-6
        rect = [self._bounds(b) for b in bs]
        before = [set() for _ in bs]
        for i, a in enumerate(bs):
            for j, b in enumerate(bs):
                if i == j:
                    continue
                ra, rb = rect[i], rect[j]
                if ra[0] >= rb[2] - e or rb[0] >= ra[2] - e or ra[1] >= rb[3] - e or rb[1] >= ra[3] - e:
                    continue
                if a[1] >= b[4] - e or a[0] >= b[3] - e or a[5] <= b[2] + e:
                    # a is behind, to the far side of, or below b; unless b is also behind a
                    if not (b[1] >= a[4] - e or b[0] >= a[3] - e or b[5] <= a[2] + e):
                        before[j].add(i)
        order, done, left = [], set(), list(range(len(bs)))
        left.sort(key=lambda i: (-(bs[i][0] * self.sa + bs[i][1] * self.ca), bs[i][2]))
        while left:
            pick = next((i for i in left if before[i] <= done), left[0])
            left.remove(pick)
            done.add(pick)
            order.append(pick)
        solid = {tuple(round(v, 3) for v in b[:6]) for b in bs}
        out = []
        for i in order:
            x0, y0, z0, x1, y1, z1, (top, front, side) = bs[i]
            w, h = x1 - x0, z1 - z0
            key = lambda *b: tuple(round(v, 3) for v in b) in solid
            if not key(x0 - w, y0, z0, x0, y1, z1):
                out.append(self.poly([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], side))
            if not key(x0, y0, z1, x1, y1, z1 + h):
                out.append(self.poly([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top))
            out.append(self.poly([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], front))
        return f'<g stroke="{EDGE}" stroke-width=".8" stroke-linejoin="round">{"".join(out)}</g>'

    def ball(self, c, r, lo, hi, lat=8, lon=14):
        """Low-poly ellipsoid shaded between two rgb colours."""
        view = (-self.sa * self.cp, -self.ca * self.cp, self.sp)
        light = (-0.42, -0.55, 0.72)
        out = []

        def at(i, j):
            t, f = math.pi * i / lat, 2 * math.pi * j / lon
            return math.sin(t) * math.cos(f), math.sin(t) * math.sin(f), math.cos(t)

        for i in range(lat):
            for j in range(lon):
                nx, ny, nz = (v / k for v, k in zip(at(i + .5, j + .5), r))
                m = math.sqrt(nx * nx + ny * ny + nz * nz)
                nx, ny, nz = nx / m, ny / m, nz / m
                if nx * view[0] + ny * view[1] + nz * view[2] <= -0.12:
                    continue
                k = max(0, nx * light[0] + ny * light[1] + nz * light[2]) ** 1.3
                fill = "#" + "".join(f"{round(a + (b - a) * min(1, k)):02x}" for a, b in zip(lo, hi))
                quad = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]
                out.append(self.poly([tuple(c[q] + r[q] * p[q] for q in range(3)) for p in quad], fill))
        return f'<g stroke="{EDGE}" stroke-width=".5" stroke-linejoin="round">{"".join(out)}</g>'


STYLE = """<style>
.bob{animation:bob 6s ease-in-out infinite}
.pulse{stroke-dasharray:26 400;animation:run 5s linear infinite}
.p2{animation-delay:-1.7s}.p3{animation-delay:-3.3s}
@keyframes bob{50%{transform:translateY(9px)}}
@keyframes run{from{stroke-dashoffset:426}to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){.bob,.pulse{animation:none}.pulse{opacity:0}}
</style>"""


def svg(name, w, h, label, body, style=""):
    doc = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
           f'role="img" aria-label="{label}">\n<title>{label}</title>\n{style}\n{body}\n</svg>\n')
    (OUT / name).write_text(doc, encoding="utf-8")
    print(f"{name:24}{len(doc.encode()) / 1024:7.1f} KB")


def floor_web(s, cx, cy, z, radius, spokes=16, rings=7):
    """Spider web lying on the floor, with light pulses along three spokes."""
    def at(k, r):
        t = 2 * math.pi * k / spokes
        return cx + r * math.cos(t), cy + r * math.sin(t), z

    d = "".join(s.path([(cx, cy, z), at(k, radius)], False) for k in range(spokes))
    for i in range(1, rings + 1):
        r = radius * (i / rings) ** 1.25
        for k in range(spokes):
            a, b, m = at(k, r), at(k + 1, r), at(k + .5, r * .9)
            pa, pm, pb = s.pt(*a), s.pt(*m), s.pt(*b)
            d += f"M{n(pa[0])} {n(pa[1])}Q{n(pm[0])} {n(pm[1])} {n(pb[0])} {n(pb[1])}"
    out = f'<path d="{d}" fill="none" stroke="#22C55E" stroke-opacity=".26" stroke-width="1.3"/>'
    for cls, k in (("", 9), (" p2", 11), (" p3", 14)):
        out += s.line([(cx, cy, z), at(k, radius)],
                      f'class="pulse{cls}" stroke="#BBF7D0" stroke-width="2.6" stroke-linecap="round"')
    return out


def logo_plaque(x, y, size, depth=12):
    """The Spidey Labs logo, unaltered, on a 3D plaque hanging from a web strand.

    The PNG is embedded because an SVG shown as an image cannot load other files.
    """
    logo = base64.b64encode((OUT / "spidey-labs-logo.png").read_bytes()).decode("ascii")
    top, _, side = GREEN
    right, bottom, pad = x + size, y + size, size * .03
    strand = x + (size - depth) / 2
    return (f'<g class="bob"><path d="M{n(strand)} -20V{n(y - depth / 2)}" stroke="#86EFAC" stroke-width="2"/>'
            f'<g stroke="{EDGE}" stroke-width=".8" stroke-linejoin="round">'
            f'<path d="M{x} {y}V{bottom}l-{depth} -{depth}V{y - depth}z" fill="{side}"/>'
            f'<path d="M{x} {y}H{right}l-{depth} -{depth}H{x - depth}z" fill="{top}"/>'
            f'<path d="M{x} {y}H{right}V{bottom}H{x}z" fill="{MINT[0]}"/></g>'
            f'<image x="{n(x + pad)}" y="{n(y + pad)}" width="{n(size - 2 * pad)}" height="{n(size - 2 * pad)}" '
            f'href="data:image/png;base64,{logo}"/></g>')


def backdrop(w, h, gx, gy):
    return (f'<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#06140D"/>'
            f'<stop offset="1" stop-color="#0C2418"/></linearGradient>'
            f'<radialGradient id="glow"><stop stop-color="#22C55E" stop-opacity=".34"/>'
            f'<stop offset="1" stop-color="#22C55E" stop-opacity="0"/></radialGradient>'
            f'<clipPath id="card"><rect width="{w}" height="{h}" rx="18"/></clipPath></defs>'
            f'<g clip-path="url(#card)"><rect width="{w}" height="{h}" fill="url(#bg)"/>'
            f'<ellipse cx="{gx}" cy="{gy}" rx="{n(w * .36)}" ry="{n(h * .62)}" fill="url(#glow)"/>')


LABEL = "Peter Kibet, @Spidey-Acer. Founder and CEO, Spidey Labs. Claude Ambassador, Kenya."
ROLE1, ROLE2 = "FOUNDER & CEO, SPIDEY LABS", "CLAUDE AMBASSADOR \u00b7 KENYA"


def hero():
    # One banner for every screen: the lettering stays readable at 360px wide.
    s = Scene(17, 28, 14.4, 72, 312)
    width = text_width("PETER KIBET")
    body = [backdrop(1200, 570, 1010, 210), floor_web(s, 62, 4, -1.2, 62)]
    s.box(-2, -2.2, -1.2, width + 4, 7, 1.2, SLAB)
    body.append(s.flush())
    s.text("PETER", 0, 0, 0, 2.4, GREEN)
    s.text("KIBET", text_width("PETER ") + 1, 0, 0, 2.4, LIME)
    body.append(s.flush())
    body.append(logo_plaque(976, 110, 200))
    body.append(flat_text("@SPIDEY-ACER", 60, 48, 6, "#86EFAC"))
    body.append(flat_text(ROLE1, 60, 424, 6, "#F8FAFC"))
    body.append(flat_text(ROLE2, 60, 486, 6, "#A3E635"))
    svg("hero.svg", 1200, 570, LABEL, "".join(body) + "</g>", STYLE)


def icon(scale=13.5, oy=218):
    return Scene(45, 32, scale, 120, oy)


def mkulima():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    for r in range(4):
        y = .8 + r * 2.6
        s.box(.6, y, 1.2, 9.8, 1.6, .5, SOIL)
        for c in range(5):
            if r in (1, 2) and c in (2, 3):
                continue
            s.box(1 + c * 1.95, y + .3, 1.7, 1, 1, .8 + .5 * ((r + c) % 3), GREEN if (r + c) % 2 else LIME)
    s.box(5.2, 5, 1.7, .9, .9, 5.6, GREEN)
    for i in range(3):
        s.box(5.2 - (i + 1) * 1.1, 5, 5 + i * .8, 1.1, .9, 1, LIME)
        s.box(6.1 + i * 1.1, 5, 6.2 + i * .8, 1.1, .9, 1, GREEN)
    svg("project-mkulima.svg", 240, 240, "3D farm plot with crop rows and a sprout", s.flush())


def verify():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(.8, 3.6, 1.2, 9.4, 4, .7, SOIL)
    shield = ["111111111", "111111111", "111111111", "111111111", "111111111",
              "111111111", "011111110", "001111100", "000111000"]
    check = {(7, 2), (6, 3), (5, 4), (4, 5), (3, 4), (2, 3), (7, 1), (6, 2), (5, 3), (4, 4), (3, 3)}
    for r, row in enumerate(shield):
        for c, bit in enumerate(row):
            if bit == "1":
                hit = (c, r) in check
                s.box(1 + c, 4.3 if hit else 4.9, 1.9 + 8 - r, 1, 2.2 if hit else 1.6, 1, MINT if hit else GREEN)
    svg("project-verify.svg", 240, 240, "3D shield with a check mark", s.flush())


def community():
    s = icon(oy=196)
    spots = [(8.4, 8.4, GREEN), (1.6, 7.2, LIME), (7.2, 1.6, LIME), (1.4, 1.4, GREEN)]
    out = []

    def hexagon(x, y, z, r):
        return [(x + r * math.cos(math.pi * k / 3 + .26), y + r * math.sin(math.pi * k / 3 + .26), z) for k in range(6)]

    for x, y, _ in spots:
        lo, up = hexagon(x, y, 0, 3), hexagon(x, y, 1.3, 3)
        faces = []
        for k in range(6):
            q = (k + 1) % 6
            mx, my = (lo[k][0] + lo[q][0]) / 2 - x, (lo[k][1] + lo[q][1]) / 2 - y
            if mx + my < 0:
                faces.append(s.poly([lo[k], lo[q], up[q], up[k]], SLAB[1] if my < mx else SLAB[2]))
        out += faces + [s.poly(up, SLAB[0])]
    out = [f'<g stroke="#22C55E" stroke-width="1" stroke-linejoin="round">{"".join(out)}</g>']
    d = "".join(s.path([(*spots[a][:2], 1.4), (*spots[b][:2], 1.4)], False)
                for a, b in ((0, 1), (0, 2), (1, 2), (1, 3), (2, 3)))
    out.append(f'<path d="{d}" fill="none" stroke="#4ADE80" stroke-width="3" stroke-dasharray="2 6" stroke-linecap="round"/>')
    for x, y, mat in spots:
        s.box(x - .9, y - .9, 1.4, 1.8, 1.8, 2.9, mat)
        out.append(s.flush())
        hi = (187, 247, 208) if mat is GREEN else (236, 252, 203)
        out.append(s.ball((x, y, 5.4), (1.15, 1.15, 1.15), (21, 100, 52), hi, 7, 12))
    svg("project-community.svg", 240, 240, "Four linked 3D figures on hexagonal tiles", "".join(out))


def validator():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(3.6, 3.6, 1.2, 3.8, 3.8, 1.5, SOIL)
    s.box(4.8, 4.8, 2.7, 1.4, 1.4, 1.4, MINT)
    for x, y, h, mat in ((8.4, 8.4, 6.4, LIME), (1, 7.6, 4, GREEN), (7.6, 1, 4, GREEN),
                         (.8, 3.2, 2.8, GREEN), (3.2, .8, 2.8, GREEN)):
        s.box(x, y, 1.2, 1.9, 1.9, h, mat)
        s.box(x + .35, y + .35, 1.2 + h, 1.2, 1.2, 1.1, MINT)
    svg("project-validator.svg", 240, 240, "Five 3D blocks seated around a table", s.flush())


def spinetics():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(2.2, 2.2, 1.2, 6.6, 6.6, .7, SOIL)
    steps = 60
    for i in range(steps):
        t = 2 * math.pi * 3 * i / steps
        s.box(5 + 2.7 * math.cos(t), 5 + 2.7 * math.sin(t), 1.9 + 7.4 * i / steps, 1.1, 1.1, .6,
              LIME if (i // 20) % 2 else GREEN)
    body = s.flush() + s.ball((5.5, 5.5, 11.2), (1.8, 1.8, 1.8), (21, 100, 52), (236, 252, 203))
    svg("project-spinetics.svg", 240, 240, "3D coil spring with a ball on top", body)


def chess():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    for i in range(4):
        for j in range(4):
            s.box(.5 + i * 2.5, .5 + j * 2.5, 1.2, 2.5, 2.5, .5, MINT if (i + j) % 2 else SOIL)
    body = s.flush()
    s.box(5.5, 5.5, 1.7, 3.6, 3.6, .9, GREEN)
    s.box(6, 6, 2.6, 2.6, 2.6, 4, GREEN)
    s.box(5.5, 5.5, 6.6, 3.6, 3.6, .9, GREEN)
    for x in (5.5, 7.9):
        for y in (5.5, 7.9):
            s.box(x, y, 7.5, 1.2, 1.2, 1.2, GREEN)
    body += s.flush()
    s.box(1.1, 1.1, 1.7, 2.6, 2.6, .8, LIME)
    s.box(1.7, 1.7, 2.5, 1.4, 1.4, 1.9, LIME)
    body += s.flush() + s.ball((2.4, 2.4, 5.3), (1.25, 1.25, 1.25), (92, 143, 18), (236, 252, 203), 7, 12)
    svg("project-chess.svg", 240, 240, "3D rook and pawn on a chessboard", body)


def study():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    z = 1.2
    for x, y, w, d, mat in ((.8, .8, 9.4, 9.4, GREEN), (1.6, 1.2, 8, 8.4, LIME), (1.2, 2, 8, 7.4, GREEN)):
        s.box(x, y, z, w, d, .5, mat)
        s.box(x + .4, y + .4, z + .5, w - .8, d - .8, 1.3, MINT)
        s.box(x, y, z + 1.8, w, d, .5, mat)
        z += 2.3
    s.box(3.4, 4.2, z, 3.6, .8, .3, MINT)
    s.box(3.4, 6, z, 3.6, .8, .3, MINT)
    svg("project-study.svg", 240, 240, "Stack of three 3D books", s.flush())


def pixels(s, rows, y, z, mats, depth=1.6):
    """Stands a pixel picture upright; raised pixels come forward."""
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch != ".":
                lift = .6 if ch == "m" else 0
                s.box(1 + c, y - lift, z + len(rows) - 1 - r, 1, depth + lift, 1, mats[ch])


def threat():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(.8, 3.6, 1.2, 9.4, 4, .7, SOIL)
    rows = ["..lllll..", ".ll...ll.", ".ll...ll.", "ggggggggg", "gggmmmggg",
            "gggmmmggg", "ggggmgggg", "ggggmgggg", "ggggggggg"]
    pixels(s, rows, 4.8, 1.9, {"g": GREEN, "l": LIME, "m": MINT})
    svg("data-threat.svg", 240, 240, "3D padlock", s.flush())


def leaf():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(.8, 3.6, 1.2, 9.4, 4, .7, SOIL)
    rows = ["....l....", "...lgg...", "..lgmgg..", ".lmgmgmg.", ".lgmmmgg.",
            ".lmgmgmg.", "..gmmmg..", "...gmg...", "....m....", "....m...."]
    pixels(s, rows, 4.8, 1.9, {"g": GREEN, "l": LIME, "m": MINT})
    svg("data-leaf.svg", 240, 240, "3D leaf with a raised vein", s.flush())


def fraud():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(.4, 3.6, 1.2, 10.2, 4, .7, SOIL)
    rows = ["ggggggggg", "ddddddddd", "ggggggggg", "gmmgggggg", "gmmgggggg", "ggggggggg", "gmgmgmglg", "ggggggggg"]
    pixels(s, rows, 4.8, 1.9, {"g": GREEN, "d": SLAB, "m": MINT, "l": LIME}, 1)
    svg("data-fraud.svg", 240, 240, "3D payment card", s.flush())


def domains():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(3, 3, 1.2, 5, 5, .8, LIME)
    s.box(4.7, 4.7, 2, 1.6, 1.6, 1.4, LIME)
    c, r = (5.5, 5.5, 7.4), 4.3
    body = s.flush() + s.ball(c, (r, r, r), (15, 90, 45), (134, 239, 172), 10, 18)
    view = (-s.sa * s.cp, -s.ca * s.cp, s.sp)
    rings = [[(math.sin(t) * math.cos(f), math.sin(t) * math.sin(f), math.cos(t))
              for f in (2 * math.pi * k / 72 for k in range(73))] for t in (math.pi * q for q in (.28, .5, .72))]
    rings += [[(math.sin(t) * math.cos(f), math.sin(t) * math.sin(f), math.cos(t))
               for t in (2 * math.pi * k / 72 for k in range(73))] for f in (math.pi * q for q in (.05, .3, .55, .8))]
    d = ""
    for ring in rings:
        for a, b in zip(ring, ring[1:]):
            if sum((a[i] + b[i]) * view[i] for i in range(3)) > 0:
                d += s.path([tuple(c[i] + r * 1.02 * p[i] for i in range(3)) for p in (a, b)], False)
    body += f'<path d="{d}" fill="none" stroke="#F0FDF4" stroke-width="2.2" stroke-linecap="round"/>'
    svg("data-domains.svg", 240, 240, "3D globe on a stand", body)


def wafer():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    bad = {(2, 7), (3, 7), (3, 6), (4, 6), (4, 5), (7, 3)}
    for i in range(11):
        for j in range(11):
            if (i - 5) ** 2 + (j - 5) ** 2 <= 27:
                hit = (i, j) in bad
                s.box(i, j, 1.2, 1, 1, 2.6 if hit else 1, MINT if hit else (GREEN if (i + j) % 2 else LIME))
    svg("data-wafer.svg", 240, 240, "3D wafer map with raised faulty cells", s.flush())


def solar():
    s = icon()
    s.box(0, 0, 0, 11, 11, 1.2, SLAB)
    s.box(4.7, 6, 1.2, 1.6, 1.6, 3.4, MINT)
    body = s.flush()

    def at(u, v, lift=0):
        return .6 + 9.8 * u, 1 + 8 * v, 2.2 + 5 * v + lift

    body += s.poly([at(0, 0), at(1, 0), at(1, 0, .8), at(0, 0, .8)], GREEN[1])
    body += s.poly([at(0, 0), at(0, 1), at(0, 1, .8), at(0, 0, .8)], GREEN[2])
    body += s.poly([at(0, 0, .8), at(1, 0, .8), at(1, 1, .8), at(0, 1, .8)], MINT[1])
    for i in range(4):
        for j in range(3):
            u, v = .03 + i * .2425, .04 + j * .32
            body += s.poly([at(u, v, .8), at(u + .215, v, .8), at(u + .215, v + .28, .8), at(u, v + .28, .8)],
                           "#17803D" if (i + j) % 2 else "#0F5A2C")
    body = f'<g stroke="{EDGE}" stroke-width=".8" stroke-linejoin="round">{body}</g>'
    body += s.ball((1.6, 9.4, 11.2), (1.7, 1.7, 1.7), (92, 143, 18), (236, 252, 203))
    svg("data-solar.svg", 240, 240, "3D solar panel under a sun", body)


def link(name, text, mat):
    """An entry link: raised lettering on a slab, lit and turned like the banner."""
    s = Scene(17, 28, 5.5, 15, 88)
    s.box(0, -2.4, -1.6, 50, 7.4, 1.6, SLAB)
    body = s.flush()
    s.text(text, (50 - text_width(text)) / 2, 0, 0, 2.4, mat)
    svg(f"link-{name}.svg", 290, 106, text.title(), body + s.flush())


def links():
    for i, (name, text) in enumerate((("spideylabs", "LABS"), ("website", "WEBSITE"), ("linkedin", "LINKEDIN"),
                                      ("x", "X.COM"), ("medium", "MEDIUM"), ("email", "EMAIL"))):
        link(name, text, LIME if i % 2 else GREEN)


def divider():
    s = Scene(45, 32, 9, 600, 27)
    d = "M20 20Q310 34 582 20M618 20Q890 34 1180 20"
    out = [f'<path d="{d}" fill="none" stroke="#22C55E" stroke-width="2" stroke-opacity=".7"/>']
    for x in (160, 310, 460, 740, 890, 1040):
        k = Scene(45, 32, 5, x, 31)
        k.box(0, 0, 0, 1.4, 1.4, 1.4, LIME if x in (310, 890) else GREEN)
        out.append(k.flush())
    s.box(0, 0, 0, 1.8, 1.8, 1.6, GREEN)
    out.append(s.flush())
    svg("divider.svg", 1200, 40, "Divider", "".join(out))


if __name__ == "__main__":
    for build in (hero, mkulima, verify, community, validator, spinetics, chess, study,
                  threat, leaf, fraud, domains, wafer, solar, links, divider):
        build()
