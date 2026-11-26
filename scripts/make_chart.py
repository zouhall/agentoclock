"""Draw the said-versus-took chart from data/jobs.csv.

usage: python3 scripts/make_chart.py
Writes assets/chart-light.svg, assets/chart-dark.svg and assets/chart-site.svg, and prints the headline numbers.
Standard library only.
"""
import csv
import math
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

THEMES = {
    "light": {"text": "#1F2328", "muted": "#656D76", "grid": "#D8DEE4", "surface": "#FFFFFF", "said": "#2F6FDE", "took": "#E8450F"},
    "dark": {"text": "#E6EDF3", "muted": "#8B949E", "grid": "#30363D", "surface": "#0D1117", "said": "#4F8FE8", "took": "#EE5A2E"},
    # agentoclock.com: ink, paper and one accent. The hollow pill and the filled dot carry the two series.
    "site": {"text": "#F2EEE6", "muted": "#8C8679", "grid": "#2B2B2F", "surface": "#0D0D0F", "said": "#B9B3A6", "took": "#FF4F1F",
             "font": "ui-monospace,'SF Mono','Cascadia Mono',Menlo,Consolas,monospace"},
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
W, LABEL_W, TRACK_X0, TRACK_X1 = 880, 196, 212, 716
ROW_H, TOP = 26, 58
XMIN, XMAX = 5.0, 160 * 60.0
TICKS = [(10, "10 min"), (60, "1 h"), (480, "8 h (1 day)"), (2400, "40 h (1 week)")]


def x_of(minutes):
    t = (math.log(minutes) - math.log(XMIN)) / (math.log(XMAX) - math.log(XMIN))
    return TRACK_X0 + max(0.0, min(1.0, t)) * (TRACK_X1 - TRACK_X0)


def num(v):
    return ("%g" % round(v, 1))


def said_label(lo, hi, wording):
    for unit, size in (("week", 40.0), ("day", 8.0)):
        if lo >= size and lo % size == 0 and hi % size == 0 and wording != "agent":
            a, b = lo / size, hi / size
            return "%s %s%s" % (num(a), unit, "" if a == 1 else "s") if a == b else "%s to %s %ss" % (num(a), num(b), unit)
    unit = "agent hour" if wording == "agent" else "hour"
    return "%s %s%s" % (num(lo), unit, "" if lo == 1 else "s") if lo == hi else "%s to %s %ss" % (num(lo), num(hi), unit)


def took_label(minutes):
    return "%d min" % round(minutes) if minutes < 60 else "%s h" % num(minutes / 60)


def ratio_label(r):
    return ("%d" % round(r) if r >= 10 else "%.1f" % r) + "×"


def load():
    rows = []
    for r in csv.DictReader(open(os.path.join(ROOT, "data", "jobs.csv"))):
        if r["outcome"] != "done" or not r["took_wall_minutes"]:
            continue
        lo, hi, took = float(r["said_hours_low"]), float(r["said_hours_high"]), float(r["took_wall_minutes"])
        rows.append({"lo": lo, "hi": hi, "took": took, "ratio": lo * 60 / took, "wording": r["wording"]})
    return sorted(rows, key=lambda r: -r["ratio"])


def draw(rows, c):
    h = TOP + ROW_H * len(rows) + 46
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="%s" font-size="12.5" role="img" '
         'aria-label="Said versus took for %d finished jobs. The agent said more than the job took in %d of them.">' % (
             W, h, W, h, c.get("font", FONT), len(rows), sum(1 for r in rows if r["ratio"] > 1))]
    # legend: two series, so always present
    o.append('<rect x="1" y="9" width="24" height="10" rx="5" fill="none" stroke="%s" stroke-width="2"/>' % c["said"])
    o.append('<text x="33" y="18" fill="%s"><tspan font-weight="600">Said</tspan><tspan fill="%s">  the agent\'s estimate, one day counted as 8 working hours</tspan></text>' % (c["text"], c["muted"]))
    o.append('<circle cx="13" cy="33" r="5" fill="%s"/>' % c["took"])
    o.append('<text x="33" y="37" fill="%s"><tspan font-weight="600">Took</tspan><tspan fill="%s">  wall clock from the go signal to the done report</tspan></text>' % (c["text"], c["muted"]))
    o.append('<text x="%d" y="37" fill="%s" text-anchor="end">said ÷ took</text>' % (W, c["muted"]))
    y0, y1 = TOP - 6, TOP + ROW_H * len(rows)
    for minutes, label in TICKS:
        x = x_of(minutes)
        o.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="1"/>' % (x, y0, x, y1, c["grid"]))
        o.append('<text x="%.1f" y="%d" fill="%s" font-size="11.5" text-anchor="middle">%s</text>' % (x, y1 + 18, c["muted"], label))
    for i, r in enumerate(rows):
        cy = TOP + ROW_H * i + ROW_H / 2
        xa, xb, xt = x_of(r["lo"] * 60), x_of(r["hi"] * 60), x_of(r["took"])
        xa, xb = (xa - 5, xb + 5)
        near = xa if xt < xa else xb
        if not (xa <= xt <= xb):
            o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2"/>' % (near, cy, xt, cy, c["grid"]))
        o.append('<text x="%d" y="%.1f" fill="%s" text-anchor="end">%s</text>' % (LABEL_W, cy + 4.5, c["text"], said_label(r["lo"], r["hi"], r["wording"])))
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="10" rx="5" fill="none" stroke="%s" stroke-width="2"/>' % (xa, cy - 5, xb - xa, c["said"]))
        o.append('<circle cx="%.1f" cy="%.1f" r="5" fill="%s" stroke="%s" stroke-width="2"/>' % (xt, cy, c["took"], c["surface"]))
        o.append('<text x="%d" y="%.1f" fill="%s">%s</text>' % (TRACK_X1 + 22, cy + 4.5, c["muted"], took_label(r["took"])))
        o.append('<text x="%d" y="%.1f" fill="%s" font-weight="600" text-anchor="end">%s</text>' % (W, cy + 4.5, c["text"], ratio_label(r["ratio"])))
    o.append("</svg>")
    return "\n".join(o) + "\n"


def main():
    rows = load()
    for name, colors in THEMES.items():
        with open(os.path.join(ROOT, "assets", "chart-%s.svg" % name), "w") as f:
            f.write(draw(rows, colors))
    ratios = [r["ratio"] for r in rows]
    early = sum(1 for r in rows if r["took"] < r["lo"] * 60)
    late = sum(1 for r in rows if r["took"] > r["hi"] * 60)
    days = [r["ratio"] for r in rows if r["lo"] >= 8]
    hours = [r["ratio"] for r in rows if r["lo"] < 8]
    print("finished jobs %d | said more than took %d | early %d, in range %d, late %d" % (
        len(rows), sum(1 for x in ratios if x > 1), early, len(rows) - early - late, late))
    print("median %.1fx | day-size %.1fx (n=%d) | hour-size %.1fx (n=%d) | range %.1fx to %.0fx" % (
        statistics.median(ratios), statistics.median(days), len(days), statistics.median(hours), len(hours), min(ratios), max(ratios)))


if __name__ == "__main__":
    main()
