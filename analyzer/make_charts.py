#!/usr/bin/env python3
"""Render the win-rate charts used in README.md (docs/winrate_bars.png and
docs/payoff_curve.png). Numbers are hardcoded from the study-month evaluation
(analyzer/presets.py), the 20-year validation (reports/longterm.md) and the
payoff sweep (reports/longterm.md appendix).

Only needed to regenerate the committed PNGs; requires Pillow (the analysis
scripts themselves stay stdlib-only).

Usage:
    python analyzer/make_charts.py
"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs')

FONT = 'C:/Windows/Fonts/arial.ttf'

GREEN = (46, 125, 50)     # study month
AMBER = (249, 168, 37)    # 20-year validation
GRAY = (117, 117, 117)    # random baseline
INK = (33, 33, 33)
GRID = (224, 224, 224)
BG = (255, 255, 255)


def font(size, bold=False):
    path = 'C:/Windows/Fonts/arialbd.ttf' if bold else FONT
    if not os.path.exists(path):
        path = FONT
    return ImageFont.truetype(path, size)


def winrate_bars():
    # (label, win%, color, note)
    rows = [
        ('PRECISION — 1 month (n=23)', 91.3, GREEN),
        ('EDGE — 1 month (n=39)', 89.7, GREEN),
        ('Coin-flip baseline — 1 month, same ratio', 86.1, GRAY),
        ('PRECISION — 20 years (n=9,050)', 83.6, AMBER),
        ('EDGE — 20 years (n=15,487)', 83.1, AMBER),
        ('Pullback 07-21 — 20 years (n=22,333)', 81.3, AMBER),
        ('Coin-flip baseline — 20 years, same ratio', 78.9, GRAY),
    ]
    W, H = 1280, 600
    left = 460
    top = 90
    bar_h = 46
    gap = 14
    max_val = 100.0
    plot_w = W - left - 130

    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 28), 'Win rate — study month vs 20-year validation',
           font=font(26, bold=True), fill=INK)
    d.text((40, 64), 'A high win rate is TP/SL geometry, not skill: still ~80% over 20 years, but PF < 1 (losing).',
           font=font(17), fill=(97, 97, 97))

    y = top
    for label, v, color in rows:
        d.text((left, y + 12), label, font=font(18), fill=INK, anchor='lm')
        x0 = left
        x1 = left + plot_w * v / max_val
        d.rounded_rectangle([x0, y, x1, y + bar_h], radius=8, fill=color)
        d.text((x1 + 10, y + bar_h / 2), f'{v:.1f}%', font=font(18, bold=True),
               fill=color, anchor='lm')
        y += bar_h + gap

    # legend (one row, left-aligned)
    lx = 40
    ly = top + len(rows) * (bar_h + gap) + 18
    for lab, col in (('study month Nov-Dec 2026', GREEN), ('20-year validation (2004-2026)', AMBER),
                     ('coin-flip baseline', GRAY)):
        d.rounded_rectangle([lx, ly, lx + 18, ly + 18], radius=4, fill=col)
        d.text((lx + 26, ly + 9), lab, font=font(15), fill=INK, anchor='lm')
        lx += 26 + d.textlength(lab, font=font(15)) + 34

    img.save(os.path.join(DOCS, 'winrate_bars.png'))


def payoff_curve():
    # pullback London 08-13, SL=2.0xATR, 20y: (tp_mult, actual win%)
    actual = [(0.3, 79.8), (0.5, 73.5), (0.8, 65.7), (1.0, 61.2), (1.5, 52.7), (2.0, 46.4)]
    floor = [(tp, 100 * 2.0 / (tp + 2.0)) for tp, _ in actual]

    W, H = 1280, 560
    left = 110
    top = 80
    plot_w = W - left - 90
    plot_h = H - top - 120
    ymax = 100.0
    ymin = 40.0

    def px(tp):
        return left + plot_w * tp / 2.0

    def py(v):
        return top + plot_h * (1 - (v - ymin) / (ymax - ymin))

    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 26), 'Win rate vs TP/SL ratio — London pullback, SL=2.0xATR, 20 years',
           font=font(26, bold=True), fill=INK)
    d.text((40, 62), 'Actual win rate tracks the mechanical floor SL/(TP+SL): high accuracy = ratio, not edge.',
           font=font(17), fill=(97, 97, 97))

    # grid + y labels
    for gv in (40, 50, 60, 70, 80, 90, 100):
        d.line([left, py(gv), left + plot_w, py(gv)], fill=GRID, width=1)
        d.text((left - 12, py(gv)), f'{gv}%', font=font(16), fill=(97, 97, 97), anchor='rm')
    for tp in (0.0, 0.5, 1.0, 1.5, 2.0):
        d.text((px(tp), top + plot_h + 14), f'{tp:g}xATR', font=font(16), fill=(97, 97, 97), anchor='mm')

    # floor line (dashed)
    for i in range(0, len(floor) - 1):
        x0, y0 = px(floor[i][0]), py(floor[i][1])
        x1, y1 = px(floor[i + 1][0]), py(floor[i + 1][1])
        d.line([x0, y0, x1, y1], fill=GRAY, width=3)
    for tp, v in floor:
        d.ellipse([px(tp) - 5, py(v) - 5, px(tp) + 5, py(v) + 5], fill=GRAY)
    d.text((px(0.28), py(floor[0][1]) - 26), 'mechanical floor SL/(TP+SL)', font=font(16), fill=GRAY)

    # actual
    for i in range(len(actual) - 1):
        x0, y0 = px(actual[i][0]), py(actual[i][1])
        x1, y1 = px(actual[i + 1][0]), py(actual[i + 1][1])
        d.line([x0, y0, x1, y1], fill=AMBER, width=4)
    for tp, v in actual:
        d.ellipse([px(tp) - 7, py(v) - 7, px(tp) + 7, py(v) + 7], fill=AMBER)
        d.text((px(tp), py(v) - 18), f'{v:.1f}%', font=font(16, bold=True), fill=AMBER, anchor='mm')
    d.text((px(1.35), py(actual[4][1]) - 34), 'actual win rate (20 years)', font=font(16), fill=AMBER)

    d.text((40, H - 36), 'Every point on this curve is net-negative (PF 0.69-0.92). A 95% win rate needs a ~1:19 payoff - guaranteed negative expectancy.',
           font=font(15), fill=(158, 158, 158))
    img.save(os.path.join(DOCS, 'payoff_curve.png'))


def main():
    os.makedirs(DOCS, exist_ok=True)
    winrate_bars()
    payoff_curve()
    print('wrote docs/winrate_bars.png, docs/payoff_curve.png')


if __name__ == '__main__':
    main()
