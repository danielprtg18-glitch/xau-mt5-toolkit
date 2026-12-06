#!/usr/bin/env python3
"""Render the win-rate charts used in README.md (docs/winrate_bars.png and
docs/payoff_curve.png). Numbers are hardcoded from the study-month evaluation
(analyzer/presets.py, analyzer/pro.py), the 20-year validations
(reports/longterm.md, reports/pro_longterm.md) and the payoff sweep
(reports/longterm.md appendix).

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
    # (label, win%, pf, color) — month numbers from analyzer/presets.py and
    # analyzer/pro.py (test window), 20y numbers from reports/longterm.md and
    # reports/pro_longterm.md
    month = [
        ('PRECISION pullback (n=23)', 91.3, 1.46),
        ('Pro confluence, best win — test (n=33)', 90.9, 1.03),
        ('EDGE fade_rsi (n=39)', 89.7, 1.38),
        ('Pro confluence, best PF — test (n=17)', 82.4, 1.46),
    ]
    years = [
        ('Pro confluence, best win (n=19,671)', 84.6, 0.75),
        ('PRECISION pullback (n=9,050)', 83.6, 0.71),
        ('EDGE fade_rsi (n=15,487)', 83.1, 0.80),
        ('Pullback 07-21 (n=22,333)', 81.3, 0.75),
        ('Pro confluence, best PF (n=13,514)', 73.5, 0.77),
    ]
    baseline = [('Coin-flip baseline, same ratio', 86.1, 0.93),
                ('Coin-flip baseline, same ratio', 78.9, 0.65)]

    W, H = 1280, 940
    left = 480
    top = 132
    bar_h = 42
    gap = 12
    max_val = 100.0
    plot_w = W - left - 260

    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 26), 'Win rate — study month vs 20-year validation',
           font=font(26, bold=True), fill=INK)
    d.text((40, 62), 'A high win rate is TP/SL geometry, not skill: still ~80% over 20 years, but PF < 1 (losing).',
           font=font(17), fill=(97, 97, 97))
    d.text((40, 90), 'XauPulse Pro = 6-indicator confluence (RSI, Stoch, MACD, Bollinger, candle, EMA200) behind the M30 trend gate.',
           font=font(17), fill=(97, 97, 97))

    def group_header(y, text, color):
        d.rounded_rectangle([40, y + 4, 52, y + 22], radius=4, fill=color)
        d.text((62, y + 13), text, font=font(19, bold=True), fill=INK, anchor='lm')
        return y + 40

    def bar(y, label, v, pf, color):
        text_col = (214, 116, 0) if color == AMBER else color
        d.text((left - 14, y + bar_h / 2), label, font=font(18), fill=INK, anchor='rm')
        x1 = left + plot_w * v / max_val
        d.rounded_rectangle([left, y, x1, y + bar_h], radius=8, fill=color)
        d.text((x1 + 12, y + bar_h / 2), f'{v:.1f}%', font=font(18, bold=True),
               fill=text_col, anchor='lm')
        d.text((x1 + 96, y + bar_h / 2), f'PF {pf:.2f}', font=font(17),
               fill=(97, 97, 97), anchor='lm')
        return y + bar_h + gap

    y = group_header(top, 'Study month, Nov-Dec 2026 (small samples)', GREEN)
    for label, v, pf in month:
        y = bar(y, label, v, pf, GREEN)
    y = bar(y, baseline[0][0], baseline[0][1], baseline[0][2], GRAY)

    y = group_header(y + 16, '20-year validation, 2004-06 .. 2026-01', AMBER)
    for label, v, pf in years:
        y = bar(y, label, v, pf, AMBER)
    y = bar(y, baseline[1][0], baseline[1][1], baseline[1][2], GRAY)

    d.text((40, y + 22),
           'Every amber bar is net-negative after costs (PF 0.69-0.80) across ~9k-22k trades; '
           'the green bars are n=17-39 samples, i.e. noise.',
           font=font(16), fill=(97, 97, 97))
    d.text((40, y + 50),
           'Pro confluence lifts win% a few points above its baseline but stays below PF 1.0 - '
           'fusing indicators does not beat the payoff math.',
           font=font(16), fill=(97, 97, 97))

    img.save(os.path.join(DOCS, 'winrate_bars.png'))


def payoff_curve():
    # pullback London 08-13, SL=2.0xATR, 20y: (tp_mult, actual win%)
    actual = [(0.3, 79.8), (0.5, 73.5), (0.8, 65.7), (1.0, 61.2), (1.5, 52.7), (2.0, 46.4)]
    floor = [(tp, 100 * 2.0 / (tp + 2.0)) for tp, _ in actual]

    W, H = 1280, 560
    left = 110
    top = 104
    plot_w = W - left - 90
    plot_h = H - top - 120
    ymax = 100.0
    ymin = 40.0
    dark_amber = (214, 116, 0)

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
        dy = 24 if tp == 2.0 else -18
        d.text((px(tp), py(v) + dy), f'{v:.1f}%', font=font(16, bold=True),
               fill=dark_amber, anchor='mm')
    d.text((px(0.95), py(49)), 'actual win rate (20 years)', font=font(16),
           fill=dark_amber, anchor='mm')

    d.text((40, H - 56), 'Every point on this curve is net-negative (PF 0.69-0.92). Pro confluence finalists sit on the same floor (PF 0.69-0.79).',
           font=font(15), fill=(158, 158, 158))
    d.text((40, H - 32), 'A 95% win rate needs a ~1:19 payoff - guaranteed negative expectancy after spread.',
           font=font(15), fill=(158, 158, 158))
    img.save(os.path.join(DOCS, 'payoff_curve.png'))


def main():
    os.makedirs(DOCS, exist_ok=True)
    winrate_bars()
    payoff_curve()
    print('wrote docs/winrate_bars.png, docs/payoff_curve.png')


if __name__ == '__main__':
    main()
