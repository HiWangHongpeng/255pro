"""绘制 FIT 实际计时轴。各趟按自己的开始事件对齐，不平移对照数据。"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def draw(report, font_path):
    runs = report['runs']
    order = [('moving', '连续移动'), ('short', '先停 5 秒，再停 25 秒'),
             ('still', '两次各停 15 秒'), ('long', '先停 25 秒，再停 5 秒')]
    order = [(name, text) for name, text in order if name in runs]
    height = 262+len(order)*150
    image = Image.new('RGB', (1380, height), 'white')
    dc = ImageDraw.Draw(image)
    ink, muted, grid = '#153144', '#4d6275', '#d7e2e8'
    colors = ('#016963', '#354fa1')
    accent = '#bb490c'
    fonts = {}

    def label(x, y, text, size=18, fill=ink, anchor='lm'):
        if size not in fonts:
            fonts[size] = ImageFont.truetype(str(font_path), size)
        dc.text((x, y), text, font=fonts[size], fill=fill, anchor=anchor)

    def pos(t):
        return round(312+t*10)

    label(34, 43, '原地停留前后，FIT 何时写入位置？', 34)
    label(1340, 43, 'FR255   /   断网模拟器', 20, muted, 'rm')
    for x, color, text in [(38, colors[0], '地图字段'), (203, colors[1], '纯计时字段')]:
        dc.line((x, 86, x, 109), color, width=5)
        label(x+17, 98, text, 18, color)
    dc.line((400, 98, 442, 98), accent, width=7)
    label(455, 98, '停留点最后一条记录至恢复移动后首个输入点的记录，标注间隔秒数', 18)
    label(34, 150, '回放条件', 17, muted)
    label(1210, 150, '位置数', 17, muted, 'mm')
    label(1314, 150, '最长间隔', 17, muted, 'mm')
    for t in range(0, 81, 10):
        label(pos(t), 150, f'{t}s', 16, muted, 'mm')
    for i, (name, title) in enumerate(order):
        top = 175+150*i
        dc.rectangle((18, top, 1362, top+140), '#f3f7fa' if i%2 == 0 else '#f8fafb')
        label(32, top+70, title, 18)
        for t in range(0, 81, 10):
            dc.line((pos(t), top, pos(t), top+140), grid)
        for j, field in enumerate(('map', 'control')):
            row = runs[name][field]
            fit = row['fit']
            end, = fit['crosscheck']['actions']['stop']
            y = top+44+j*63
            label(274, y, '地图' if not j else '计时', 18, colors[j], 'rm')
            label(1210, y, str(fit['timer_gps']), 21, colors[j], 'mm')
            label(1314, y, f'{fit["max_gap_s"]:g} s', 20, colors[j], 'mm')
            dc.line((pos(0), y, pos(end), y), '#adbfc7', width=3)
            for crossing in row['crossings']:
                if not crossing['hold_s'] or not crossing['exact']:
                    continue
                gap = crossing['interval']
                a, b = pos(gap['start_s']), pos(gap['end_s'])
                dc.line((a, y, b, y), accent, width=6)
                label((a+b)//2, y-22, f'{gap["gap_s"]:g}s', 18, accent, 'mm')
            for t, _ in row['fixes']:
                dc.line((pos(t), y-12, pos(t), y+12), colors[j], width=4)
    label(32, height-56, '每条竖线表示一条含位置的记录。横轴从各自的开始事件起算，最长间隔包含起止边界。', 18, muted)
    label(32, height-24, '橙线只标出两端均匹配的位置对。没有橙线时需查原始记录，不能推断连续定位。', 18, muted)
    return image


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--font', default='NotoSansCJK-Regular.ttc')
    args = parser.parse_args()
    draw(json.loads(args.report.read_text()), args.font).save(args.output)
