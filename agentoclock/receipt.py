"""The receipt: a text version for the terminal and a PNG to share.

The PNG is drawn with the standard library only (zlib and struct), in a 5x7 dot-matrix
font, so it works on any machine with no image library and no browser.
It shows numbers, fixed labels and the matched duration phrase. Nothing else from the logs.
"""
from __future__ import annotations

import math
import struct
import unicodedata
import zlib

INK = (13, 13, 15)
PAPER = (242, 238, 230)
ACCENT = (255, 79, 31)
FAINT = (122, 116, 104)
BG = (13, 13, 15)

# Classic 5x7 column font for ASCII 32..126. Each glyph is 5 columns, bit 0 is the top row.
_FONT = (
    "0000000000" "00005F0000" "0007000700" "147F147F14" "242A7F2A12" "2313086462" "3649552250" "0005030000"
    "001C224100" "0041221C00" "082A1C2A08" "08083E0808" "0050300000" "0808080808" "0060600000" "2010080402"
    "3E5149453E" "00427F4000" "4261514946" "2141454B31" "1814127F10" "2745454539" "3C4A494930" "0171090503"
    "3649494936" "064949291E" "0036360000" "0056360000" "0008142241" "1414141414" "4122140800" "0201510906"
    "324979413E" "7E1111117E" "7F49494936" "3E41414122" "7F4141221C" "7F49494941" "7F09090101" "3E41415132"
    "7F0808087F" "00417F4100" "2040413F01" "7F08142241" "7F40404040" "7F0204027F" "7F0408107F" "3E4141413E"
    "7F09090906" "3E4151215E" "7F09192946" "4649494931" "01017F0101" "3F4040403F" "1F2040201F" "7F2018207F"
    "6314081463" "0304780403" "6151494543" "00007F4141" "0204081020" "41417F0000" "0402010204" "4040404040"
    "0001020400" "2054545478" "7F48444438" "3844444420" "384444487F" "3854545418" "087E090102" "081454543C"
    "7F08040478" "00447D4000" "2040443D00" "007F102844" "00417F4000" "7C04180478" "7C08040478" "3844444438"
    "7C14141408" "081414187C" "7C08040408" "4854545420" "043F444020" "3C4040207C" "1C2040201C" "3C4030403C"
    "4428102844" "0C5050503C" "4464544C44" "0008364100" "00007F0000" "0041360800" "0808221C08"
)
_GLYPHS = {chr(32 + i): [int(_FONT[i * 10 + j:i * 10 + j + 2], 16) for j in range(0, 10, 2)] for i in range(len(_FONT) // 10)}
_GLYPHS["×"] = [0x22, 0x14, 0x08, 0x14, 0x22]  # multiplication sign
_PLAIN = str.maketrans({"\u2013": "-", "\u2014": "-", "\u2248": "~", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def plain(s):
    """Dashes, ≈ and curly quotes as their ASCII twins, accents dropped, so the 5x7 font can draw them."""
    s = unicodedata.normalize("NFKD", s.translate(_PLAIN))
    return "".join(ch for ch in s if not unicodedata.combining(ch))


class Canvas:
    def __init__(self, width, height, color):
        self.w, self.h = width, height
        self.px = bytearray(bytes(color) * (width * height))

    def rect(self, x, y, w, h, color):
        x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(self.w, int(x + w)), min(self.h, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def text(self, x, y, s, scale, color, gap=1):
        """Draw text with its top-left corner at (x, y). Returns the x after the last glyph."""
        dot = scale - 1 if scale >= 4 else scale
        for ch in plain(s):
            cols = _GLYPHS.get(ch, _GLYPHS["?"])
            for cx, bits in enumerate(cols):
                for cy in range(7):
                    if bits >> cy & 1:
                        self.rect(x + cx * scale, y + cy * scale, dot, dot, color)
            x += (5 + gap) * scale
        return x

    def text_right(self, x_right, y, s, scale, color):
        self.text(x_right - text_width(s, scale), y, s, scale, color)

    def dashes(self, x, y, w, color, on=6, off=6, thick=2):
        xx = x
        while xx < x + w:
            self.rect(xx, y, min(on, x + w - xx), thick, color)
            xx += on + off

    def ring(self, cx, cy, r, stroke, color):
        """Anti-alias-free ring, good enough at the sizes used here."""
        ro, ri = r + stroke / 2.0, r - stroke / 2.0
        for yy in range(int(cy - ro) - 1, int(cy + ro) + 2):
            for xx in range(int(cx - ro) - 1, int(cx + ro) + 2):
                d2 = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2
                if ri * ri <= d2 <= ro * ro:
                    self.rect(xx, yy, 1, 1, color)

    def stroke(self, x0, y0, x1, y1, width, color):
        """A thick line with round caps."""
        r = width / 2.0
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy or 1.0
        for yy in range(int(min(y0, y1) - r) - 1, int(max(y0, y1) + r) + 2):
            for xx in range(int(min(x0, x1) - r) - 1, int(max(x0, x1) + r) + 2):
                t = max(0.0, min(1.0, ((xx + 0.5 - x0) * dx + (yy + 0.5 - y0) * dy) / L2))
                if (xx + 0.5 - x0 - t * dx) ** 2 + (yy + 0.5 - y0 - t * dy) ** 2 <= r * r:
                    self.rect(xx, yy, 1, 1, color)

    def png(self):
        raw = bytearray()
        stride = self.w * 3
        for yy in range(self.h):
            raw.append(0)
            raw += self.px[yy * stride:(yy + 1) * stride]

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def text_width(s, scale, gap=1):
    s = plain(s)
    return len(s) * (5 + gap) * scale - gap * scale if s else 0


def _num(v):
    return ("%.1f" % v).rstrip("0").rstrip(".")


def fmt_minutes(minutes):
    if minutes < 10:
        return "%s min" % _num(max(0.1, minutes))
    if minutes < 60:
        return "%d min" % round(minutes)
    if minutes < 48 * 60:
        return "%s h" % _num(minutes / 60.0)
    return "%s days" % _num(minutes / 1440.0)


def fmt_ratio(r):
    return ("%d" % round(r) if r >= 10 else _num(r)) + "×"


def facts(record):
    """Everything the receipt shows, computed once from record.json."""
    pairs = [p for p in record.get("pairs", []) if p.get("kind") == "agent_work"]
    done = [p for p in pairs if p.get("outcome") == "done" and p.get("took_min")]
    done.sort(key=lambda p: -(p.get("ratio") or 0))
    speed = (record.get("speed") or {}).get("top") or {}
    claims = record.get("claims") or {}
    by_size = claims.get("by_size") or {}
    window = record.get("window") or {}
    rows = done[:5]
    late = [p for p in done if p.get("verdict") == "late"]
    if late and late[-1] not in rows:
        rows = rows + [late[-1]]
    return {
        "first": window.get("first"), "last": window.get("last"), "days": window.get("days"),
        "sized": len(pairs), "done": len(done),
        "early": sum(1 for p in done if p.get("verdict") == "early"),
        "in_range": sum(1 for p in done if p.get("verdict") == "in_range"),
        "late": len(late),
        "unasked": sum(1 for p in pairs if p.get("asked") is False),
        "rows": rows,
        "turns": speed.get("turns") or 0, "p50": speed.get("p50_min"), "p90": speed.get("p90_min"),
        "labeled": len(record.get("pairs", [])),
        "big_unchecked": max(0, (by_size.get("days") or 0) + (by_size.get("weeks") or 0)
                             - sum(1 for p in record.get("pairs", []) if p.get("size") in ("days", "weeks"))),
        "found": claims.get("found") or 0,
    }


def headline(f):
    """Two short lines. Lead with pairs when there are enough, else with speed."""
    if f["done"] >= 3:
        return ["%d of %d jobs finished" % (f["early"], f["done"]), "before the agent's own", "lowest estimate."]
    if f["p50"] is not None:
        return ["Half of my agent's turns", "finish in %s." % fmt_minutes(f["p50"])]
    return ["No agent turns found yet.", "Run a few sessions first."]


def stats(f):
    out = []
    if f["p50"] is not None:
        out.append((fmt_minutes(f["p50"]), "median turn"))
    if f["p90"] is not None:
        out.append((fmt_minutes(f["p90"]), "90% of turns finish under this"))
    if f["sized"]:
        out.append(("%d of %d" % (f["unasked"], f["sized"]), "estimates nobody asked for"))
    elif f["big_unchecked"]:
        out.append(("{:,}".format(f["big_unchecked"]), "day-size claims not checked yet"))
    return out[:3]


def checked_line(f):
    """What the labels say so far. Shown until there are enough finished jobs for the table."""
    if not f["labeled"] or f["done"] >= 3:
        return None
    return "%d claims checked. %d were agent work, %d finished." % (f["labeled"], f["sized"], f["done"])


def render_text(record):
    f = facts(record)
    lines = ["AGENT O'CLOCK"]
    if f["first"] and f["last"]:
        lines.append("{} to {}, {:,} turns".format(f["first"], f["last"], f["turns"]))
    lines.append("")
    lines += headline(f)
    if f["done"] >= 3:
        lines.append("%d inside the estimate. %d late." % (f["in_range"], f["late"]))
    elif checked_line(f):
        lines.append(checked_line(f))
    if f["rows"]:
        lines.append("")
        lines.append("%-24s %10s %9s" % ("THE AGENT SAID", "IT TOOK", "SAID/TOOK"))
        for p in f["rows"]:
            lines.append("%-24s %10s %9s" % ('"%s"' % p["phrase"][:22], fmt_minutes(p["took_min"]), fmt_ratio(p["ratio"]).replace("×", "x")))
    lines.append("")
    for value, label in stats(f):
        lines.append("%-10s %s" % (value, label))
    lines += ["", "agentoclock.com"]
    return plain("\n".join(lines))


def _mark(c, cx, cy, r, color, accent):
    """The logo: a ring, one hand, and the apostrophe outside the ring."""
    w = r * 0.32
    a = math.radians(32)
    c.ring(cx, cy, r, w, color)
    c.stroke(cx, cy, cx + r * 0.5 * math.sin(a), cy - r * 0.5 * math.cos(a), w, color)
    b = math.radians(28)
    c.stroke(cx + (r * 1.37) * math.sin(a), cy - (r * 1.37) * math.cos(a),
             cx + (r * 1.74) * math.sin(b), cy - (r * 1.74) * math.cos(b), w, accent)


def _draw(c, f, height):
    """Draw the whole receipt and return the y where it ends. Called twice: once to measure, once for real."""
    W, M, PW, pad = 1200, 60, 1080, 56
    left, right = M + pad, M + PW - pad
    c.rect(M, 40, PW, height - 80, PAPER)
    for i in range(M, M + PW, 24):  # torn edge, top and bottom
        c.rect(i, 40, 12, 8, BG)
        c.rect(i + 12, height - 48, 12, 8, BG)
    y = 96
    _mark(c, left + 30, y + 34, 26, INK, ACCENT)
    c.text(left + 84, y + 14, "AGENT O'CLOCK", 5, INK)
    if f["first"] and f["last"]:
        c.text_right(right, y + 8, "%s to %s" % (f["first"], f["last"]), 3, FAINT)
        c.text_right(right, y + 42, "{:,} turns measured".format(f["turns"]), 3, FAINT)
    y += 104
    c.dashes(left, y, right - left, FAINT)
    y += 46
    for i, line in enumerate(headline(f)):
        x = left
        if i == 0 and f["done"] >= 3:
            lead = "%d of %d" % (f["early"], f["done"])
            x = c.text(x, y, lead, 6, ACCENT)
            line = line[len(lead):]
        c.text(x, y, line, 6, INK)
        y += 62
    if f["done"] >= 3:
        c.text(left, y + 6, "%d landed inside the estimate. %d ran late." % (f["in_range"], f["late"]), 3, FAINT)
        y += 74
    else:
        if checked_line(f):
            c.text(left, y + 6, checked_line(f), 3, FAINT)
            y += 44
        y += 30
    if f["rows"]:
        c.text(left, y, "THE AGENT SAID", 3, FAINT)
        c.text_right(right - 190, y, "IT TOOK", 3, FAINT)
        c.text_right(right, y, "SAID/TOOK", 3, FAINT)
        y += 38
        c.dashes(left, y, right - left, FAINT)
        y += 16
        for p in f["rows"]:
            c.text(left, y + 8, '"%s"' % p["phrase"][:26], 4, INK)
            c.text_right(right - 190, y + 8, fmt_minutes(p["took_min"]), 4, INK)
            c.text_right(right, y + 8, fmt_ratio(p["ratio"]), 4, ACCENT if (p.get("ratio") or 0) >= 1 else FAINT)
            y += 58
            c.dashes(left, y - 8, right - left, FAINT, on=3, off=9, thick=2)
        y += 28
    for value, label in stats(f):
        c.text(left, y, value, 5, INK)
        c.text(left + 330, y + 8, label, 3, FAINT)
        y += 60
    y += 14
    c.dashes(left, y, right - left, FAINT)
    y += 34
    c.text(left, y, "Run it on your own logs.", 3, INK)
    c.text_right(right, y, "agentoclock.com", 3, INK)
    c.text(left, y + 36, "Numbers only. Nothing leaves your machine.", 3, FAINT)
    return y + 36 + 21


def render_png(record, path):
    f = facts(record)
    end = _draw(Canvas(1200, 8, BG), f, 8)
    height = end + 96
    c = Canvas(1200, height, BG)
    _draw(c, f, height)
    with open(path, "wb") as fh:
        fh.write(c.png())
