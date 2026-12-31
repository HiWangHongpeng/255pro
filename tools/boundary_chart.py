"""绘制固定慢速回放的暂停、手动圈和 FIT 逐点定位。"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def draw(trials, font_path):
    image = Image.new('RGB', (1344, 522), 'white')
    dc = ImageDraw.Draw(image)
    ink, muted, grid = '#132e42', '#486175', '#dee8ef'
    pause, gap, lap = '#d6e0e7', '#c34c1a', '#753e99'
    fonts = {}

    def text(x, y, value, size=18, color=ink, anchor='lm'):
        if size not in fonts:
            fonts[size] = ImageFont.truetype(str(font_path), size)
        dc.text((x, y), value, fill=color, font=fonts[size], anchor=anchor)

    def x(t):
        return 144 + round(t*7.4)

    text(32, 40, '暂停和分圈前后的 FIT 定位', 32)
    text(1310, 40, 'FR255    /    断网模拟器    /    5 公里每小时', 18, muted, 'rm')
    text(32, 98, '经过时间', 17, muted)
    for t in range(0, 161, 20):
        text(x(t), 98, str(t)+' s', 17, muted, 'mm')
        dc.line((x(t), 118, x(t), 356), fill=grid)
    text(32, 145, '回放输入', 18, muted)
    for a, b, label, bg in ((0, 33, '沿线前进', '#e8f3f0'), (33, 51, '原地停留', '#f8efd7'),
                            (51, 160, '沿线前进', '#e8f3f0')):
        dc.rectangle((x(a), 124, x(b), 167), fill=bg)
        text((x(a)+x(b))//2, 145, label, 17, ink, 'mm')

    for name, title, color, y in [('map', '地图字段', '#006f69', 231),
                                  ('control', '纯计时字段', '#3256a0', 328)]:
        row = trials[name]
        actions = row['decoded']['actions']
        text(32, y, title, 18, color)
        dc.line((x(0), y, x(actions['stop'][0]), y), fill='#92a7b5', width=2)
        pauses = list(zip(actions['pause'], actions['resume'], strict=True))
        for g in row['gaps']:
            dc.line((x(g['start_s']), y, x(g['end_s']), y), fill=gap, width=6)
        for a, b in pauses:
            dc.rectangle((x(a), y-19, x(b), y+19), fill=pause)
        for t in actions['manual']:
            cx = x(t)
            dc.polygon([(cx-6, y-26), (cx+6, y-26), (cx, y-16)], fill=lap)
            text(cx, y-40, f'{t:g}', 16, lap, 'mm')
        for t, _ in row['fixes']:
            dc.line((x(t), y-12, x(t), y+12), fill=color, width=3)
    for left, color, label in [(32, pause, '原厂计时暂停'), (265, lap, '手动圈及触发秒数'),
                                (570, gap, '超过 5 秒的定位间隔，仅标出计时部分')]:
        dc.rectangle((left, 398, left+19, 411), fill=color)
        text(left+29, 404, label)
    text(32, 466, '每条竖线表示计时期间有定位记录。横轴从启动计时算起，包含暂停。两组都持续播放同一条 GPX。', 18, muted)
    return image


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('image', type=Path)
    parser.add_argument('--font', default='NotoSansCJK-Regular.ttc')
    args = parser.parse_args()
    draw(json.loads(args.report.read_text())['trials'], args.font).save(args.image)
