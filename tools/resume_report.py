"""按计时段查看原厂 FIT 在暂停和恢复附近写入的位置，不导出坐标。"""
import argparse
from html import escape
from pathlib import Path

from tools.activity_fit import inspect

LABEL = {'P':'有定位', 'R':'有记录但无定位', '-':'无记录'}
SYMBOL = {'P':'●', 'R':'×', '-':'·'}


def strip(row, side):
    codes = row[side+'_strip']
    first = row['start_s'] if side=='start' else row['end_s']-len(codes)+1
    cells = []
    for j,code in enumerate(codes):
        text = f"第 {first+j:g} 秒，{LABEL[code]}"
        cells.append(f'<span class="s{code}" title="{text}" aria-label="{text}">{SYMBOL[code]}</span>')
    return (f'<div class="strip {side}"><small>{first:g}–{first+len(codes)-1:g} 秒</small>'
            f'<div class="ticks">{"".join(cells)}</div></div>')


def segment(row, last):
    a, b = row['start_s'],row['end_s']
    left = '开始' if row['window']==1 else '恢复'
    right = '停止' if last else '暂停'
    level = 'warn' if row['over_5s'] or not row['position_seconds'] else ''
    text = (f'首个定位距{left} {row["first_delay_s"]:g} 秒，最后定位距{right} {row["last_delay_s"]:g} 秒'
            if row['position_seconds'] else '整段没有定位')
    if row['shared_start'] or row['shared_end']:
        text += '。与相邻段共用边界秒'
    return f'''<div class="block">
<div class="meta"><strong>{left} {a:g} → {right} {b:g} 秒</strong>
<strong class="{level}">最长 {row['max_gap_s']:g} 秒</strong></div>
{strip(row,'start')}{strip(row,'end')}<p>{text}</p></div>'''


def card(name, fit):
    rows = fit['timer_segments']
    content = ''.join(segment(r,i==len(rows)) for i,r in enumerate(rows,1))
    total = sum(s['over_5s'] for s in rows)
    return f'''<article><h2>{escape(name)}</h2>
<p>超过 5 秒的定位间隔　段内 {total} 次 · 全程净计时 {fit['over_5s']} 次</p>
{content}</article>'''


def render(rows, notice='本地 FIT · 按文件输入顺序编号'):
    cards = ''.join(card(name,fit) for name,fit in rows)
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 暂停与恢复</title><style>
*{{box-sizing:border-box}}body{{max-width:1040px;margin:auto;padding:32px 18px;
background:#f0f5f4;color:#19394a;font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}}
header{{font-weight:700;color:#12675f}}h1{{font-size:clamp(25px,4vw,34px);margin:8px 0}}
p{{margin:6px 0}}h2{{font-size:20px;margin:0}}input{{position:absolute;opacity:0}}
label{{display:inline-block;cursor:pointer;margin:7px 5px 7px 0;padding:7px 12px;
border-radius:6px;font-size:15px;font-weight:650;background:#dde8e7}}
input:checked+label{{background:#125d60;color:white}}input:focus-visible+label{{outline:3px solid #ae490e}}
#front:checked~main .end,#back:checked~main .start{{display:none}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,416px),1fr));
gap:16px;margin:16px 0;align-items:start}}
article{{background:white;border-radius:12px;border:1px solid #d7e4e2;padding:16px;min-width:0}}
article p,footer,small{{font-size:14px;color:#466267}}
.block{{margin-top:14px;padding-top:12px;border-top:1px solid #dfe9e7}}.meta{{display:flex;
flex-wrap:wrap;justify-content:space-between;gap:4px}}.warn{{color:#ac400a}}
.ticks{{display:grid;grid-template-columns:repeat(13,minmax(0,1fr));gap:3px;margin:4px 0}}
span{{display:inline-block;width:1.5em;line-height:1.6;text-align:center;font-weight:700;border-radius:4px}}
.ticks span{{width:auto}}.sP{{background:#c5ebe1;color:#0d6356}}.sR{{background:#ffe6c9;color:#8e3907}}
.s-{{background:#e7ecef;color:#445764}}.key{{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:14px}}
@media(max-width:450px){{body{{padding:20px 10px}}article{{padding:12px}}.meta{{font-size:14px}}}}
</style>
<header>FR255 Pro　/　{escape(notice)}</header><h1>暂停与恢复附近的定位记录</h1>
<p>每格一秒，包含边界秒。切换查看每个计时段开头或结尾的 12 秒，短段显示全段。</p>
<input type="radio" name="side" id="front" checked><label for="front">开始和恢复后</label>
<input type="radio" name="side" id="back"><label for="back">暂停和停止前</label>
<div class="key"><div><span class="sP">●</span> 有定位</div>
<div><span class="sR">×</span> 有记录但无定位</div><div><span class="s-">·</span> 无记录</div></div>
<main>{cards}</main>
<footer>时间自首次开始起算。最长间隔按完整计时段计算，含首尾等待。全程净计时扣除暂停后连接各段，可能与段内次数不同。
<p>边界同秒记录无法确定按键先后，暂停与恢复在同一秒时两段都显示该秒。记录间隔不能说明实时定位速度、设备按键延迟或缺测原因。</p>
<p>只用于核查 FIT 中的实际记录，不替代原厂无字段对照、操作表和真机验收。</p></footer></html>'''


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',nargs='+',type=Path)
    parser.add_argument('--html',type=Path,required=True)
    args = parser.parse_args()
    if args.html.suffix.lower()!='.html':
        parser.error('请将报告存为 .html 文件')
    try:
        rows = [(f'活动 {i}',inspect(path)) for i,path in enumerate(args.activities,1)]
        args.html.write_text(render(rows),encoding='utf-8')
    except (ValueError,OSError) as error:
        parser.error(str(error))
