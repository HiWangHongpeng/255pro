"""在固定的模拟器 FIT 上分别核对长间隔、短时大位移和分圈摘要。"""
import argparse
from html import escape
import json
from pathlib import Path

from tools.activity_fit import inspect
from tools.fit_crosscheck import check
from tools import lap_report

GROUPS = {
    'drift': ('持续漂移', 'drift/report.json', 'runs'),
    'branch': ('六秒漂移', 'branch/results.json', 'trials'),
    'laps': ('四圈交叉对照', 'laps/results.json', 'trials'),
    'lap-clock': ('十圈与八次暂停', 'lap-clock/report.json', 'runs'),
    'write': ('四种 FIT 写入方式', 'write/report.json', 'runs'),
    'finish': ('停播与暂停对照', 'finish-previous.json', None),
}
NAMES = dict(old='旧版',new='新版',map='地图',control='纯计时',permission='仅权限',
             register='仅注册',session='仅写摘要',record='逐条写入')
PREFIX = dict(a='A 轮',b='B 轮',continuous='持续计时',pause='仅暂停',
              interrupted='停播并暂停',repeat='重复停播并暂停')


def samples():
    for group,(_,file,key) in GROUPS.items():
        source = json.loads((Path('docs/measurements')/file).read_text())
        for tag,row in (source[key] if key else source).items():
            if group=='lap-clock':
                decoded = row['fit']['crosscheck']
            else:
                decoded = row['decoded'] if key else row
            prefix,_,mode = tag.rpartition('-')
            label = (PREFIX.get(prefix,'')+' '+NAMES[mode]).strip()
            yield group,tag,label,decoded['sha256']


def review(folder):
    runs = {}
    seen = set()
    for group,tag,label,expected in samples():
        path = folder/group/(tag+'.fit')
        decoded = check(path)
        if decoded['sha256']!=expected or expected in seen:
            raise ValueError('回放与存档不一致或重复 '+group+'/'+tag)
        seen.add(expected)
        fit = inspect(path)
        runs[group+'/'+tag] = dict(group=group,label=label,sha256=expected,
            timing_agrees=decoded['timing_agrees'],issues=decoded['issues'],
            **{key:fit[key] for key in ('crc','timer_gps','over_5s','max_gap_s','lap_check',
                                       'lap_positions','finish','position_steps')})
    return runs


def render(runs):
    multi = [r for r in runs.values() if r['lap_check']['observed']>1]
    first = sum(r['lap_positions']['matching_laps']==[1] for r in multi)
    sections = []
    for k,(title,*_) in GROUPS.items():
        rows = []
        for r in runs.values():
            if r['group']!=k:
                continue
            steps = r['position_steps']
            count = len(steps['jumps'])+sum(s['status']=='jump' for s in steps['splits'])
            note = ''.join(f'<p>{escape(i)}</p>' for i in r['issues'])
            rows.append(f'<details{" open" if count else ""}><summary>{escape(r["label"])}'
                        f' · 长间隔 {r["over_5s"]} 处 · 大位移 {count} 处</summary>'
                        f'<p>计时中定位 {r["timer_gps"]} 条，最长间隔 {r["max_gap_s"]:g} 秒。</p>'
                        f'{note}<div class="ends">{lap_report.detail(r["label"],r)}</div></details>')
        sections.append(f'<h2>{title}</h2>'+''.join(rows))
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 位置与分圈复核</title><style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:840px;padding:24px 14px 60px;
font:16px/1.6 system-ui,sans-serif;color:#19323c;background:#eef3f2;overflow-wrap:anywhere}}
header{{font-weight:700;color:#01675c}}h1{{font-size:26px}}h2{{font-size:20px;margin:26px 0 8px}}
body>details{{background:#fff;padding:10px 14px;border-radius:10px;margin:8px 0}}
body>details>summary{{cursor:pointer;font-weight:650}}body>details[open]>summary{{color:#08695f}}
p{{margin:8px 0}}small{{color:#445e62;display:block}}.ends li{{margin:5px 0}}
{lap_report.STYLE}</style>
<header>FR255 PRO　/　断网模拟器 · {len(runs)} 份历史 FIT</header>
<h1>位置间隔、分圈和活动终点</h1>
<p>在 {len(multi)} 份多圈活动中，有 {first} 份的活动摘要终点仅与首圈终点重合。
展开各组查看计时内最后一次定位、末圈终点和活动摘要之间的距离。</p>
<p>长间隔指扣除暂停后仍超过 5 秒。大位移分别检查相邻定位和前后两圈的衔接，
同一次移动可能在两处出现。时间相对活动启动。六秒漂移样本提醒我们，未触发筛查仍可能有位置误差。</p>
<small>原始记录由模拟器生成，纯计时组仍加载 Connect IQ 字段。没有真机或独立实地标记，不能判断原厂记录是否达标。</small>
{''.join(sections)}</html>'''


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    try:
        rows = review(args.folder)
        if args.html:
            if args.html.suffix.lower()!='.html':
                raise ValueError('复核页应使用 .html 扩展名')
            args.html.write_text(render(rows),encoding='utf-8')
        print(json.dumps(rows,ensure_ascii=False,indent=2))
    except (OSError,ValueError) as error:
        parser.error(str(error))
