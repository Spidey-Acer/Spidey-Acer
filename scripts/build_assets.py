#!/usr/bin/env python3
"""Regenerates the 3D SVG artwork used in README.md.

    python3 scripts/build_assets.py

Standard library only, deterministic output. World axes: x runs right, y runs
away from the viewer, z runs up. The visible faces are always the front (-y),
the left side (-x) and the top (+z), so one light works for every picture.
"""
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
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "@": "01110 10001 10111 10101 10111 10000 01110",
    "&": "01100 10010 10100 01000 10101 10010 01101",
    "-": "000 000 000 111 000 000 000",
    ",": "00 00 00 00 00 01 10",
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


def spider(cx, cy, k, drop):
    """The circuit spider from gifs/XBanner.png, rebuilt in 3D. drop = strand length."""
    s = Scene(16, 20, k, cx, cy)
    out = [f'<path d="M{n(cx)} {n(cy - drop)}V{n(cy - 3 * k)}" stroke="#86EFAC" stroke-width="2"/>']
    # Hip, knee, ankle, foot for each right-hand leg; mirrored for the left.
    legs = [((1.6, 0, 1.6), (4.6, -1.2, 4.9), (6.6, -1.6, 4.0), (7.3, -1.8, 6.9)),
            ((2.0, 0, .5), (5.4, -1.4, 2.4), (8.0, -1.8, .8), (9.4, -2, 2.3)),
            ((2.0, 0, -.8), (5.3, -1.4, -.4), (7.6, -1.8, -2.8), (9.2, -2, -2.2)),
            ((1.5, 0, -2.0), (4.4, -1.2, -2.8), (5.7, -1.6, -5.6), (5.1, -1.8, -7.6))]
    dark, lit, nodes = [], [], []
    for leg in legs:
        for m in (-1, 1):
            pts = [(m * x, y, z) for x, y, z in leg]
            dark.append(s.path(pts, False))
            lit.append(s.path(pts, False))
            nodes.append(s.pt(*pts[-1]))
            nodes.append(s.pt(*pts[1]))
    j = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    out.append(f'<path d="{"".join(dark)}" {j} stroke="#04100A" stroke-width="{n(k * 1.05)}"/>')
    out.append(f'<path d="{"".join(dark)}" {j} stroke="#15803D" stroke-width="{n(k * .72)}"/>')
    out.append(f'<path d="{"".join(lit)}" {j} stroke="#4ADE80" stroke-width="{n(k * .24)}" '
               f'transform="translate({n(-k * .1)} {n(-k * .14)})"/>')
    for i, (x, y) in enumerate(nodes):
        r = k * (.62 if i % 2 == 0 else .42)
        out.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="#0A1E14" stroke="#A3E635" stroke-width="{n(k * .24)}"/>')
    lo, hi = (8, 38, 22), (74, 222, 128)
    out.append(s.ball((0, 0, .7), (2.9, 2.6, 3.3), lo, hi, 10, 18))
    out.append(s.ball((0, -.8, -3.3), (1.7, 1.6, 1.5), lo, (163, 230, 53), 7, 12))
    for m in (-1, 1):
        x, y = s.pt(m * .62, -2.2, -3.4)
        out.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(k * .34)}" fill="#F0FDF4"/>')
    p = Scene(16, 20, k * .46, *s.pt(0, -2.75, .6))
    p.text("P", -2.5, 0, -3.5, .8, MINT)
    out.append(p.flush())
    return f'<g class="bob">{"".join(out)}</g>'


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
    body.append(spider(1062, 206, 13, 280))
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
    for build in (hero, mkulima, verify, community, validator, divider):
        build()
