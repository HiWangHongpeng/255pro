"""生成不依赖网络的香港剩余爬升对照页。"""
from html import escape


def card(name, item, mode):
    result = item[mode]
    length = item.get('length_m',item.get('distance_m'))
    rows = result['checks']
    passed = sum(r['within'] for r in rows)
    label = escape(name.replace('hk100-2027-','HK100 · ').replace('translantau-2026-','TransLantau · '))
    parts = [f'<article><h2>{label}</h2><p class="meta">实算 {length/1000:.2f} km　·　{passed} / 4 在容差内</p>']
    if result['low_relief']:
        parts.append('<p class="warn">低起伏路线，手表隐藏累计值。</p>')
    if item['dtm_zero_samples']:
        parts.append(f'<p class="warn">加密网格有 {item["dtm_zero_samples"]} 个零高程样本，请核对岸线与覆盖。</p>')
    parts.append('<div class="line head"><span>进度</span><span>手表</span><span>参考</span><span>差值 / 容差</span></div>')
    for r in rows:
        delta = r['estimate_m']-r['reference_m']
        limit = r['limit_m']
        width = min(100,abs(delta)/limit*100)
        state = 'ok' if r['within'] else 'warn'
        parts.append(f'''<div class="line {state}"><strong>{r["percent"]}%</strong>
<span>{r['estimate_m']}</span><span>{r['reference_m']:.1f}</span>
<span>{delta:+.1f} / {limit:.1f}<i><b style="width:{width:.2f}%"></b></i></span></div>''')
    if passed!=4:
        parts.append('<p class="warn">超差位置　'+'、'.join(f'{r["percent"]}%' for r in rows if not r['within'])+'</p>')
    return ''.join(parts)+'</article>'


def panel(results,mode):
    rows = [c for value in results.values() for c in value[mode]['checks']]
    worst = max(abs(c['estimate_m']-c['reference_m']) for c in rows)
    passed = sum(c['within'] for c in rows)
    cards = ''.join(card(name,v,mode) for name,v in results.items())
    return f'''<section class="{mode}"><p class="total"><strong>{passed} / {len(rows)}</strong>
个位置在容差内　<span>最大绝对差 {worst:,.1f} 米</span></p><div class="grid">{cards}</div></section>'''


def render(results):
    source = ('估计值取自本地安装包的报告。' if any('archive_sha256' in row for row in results.values())
              else '制图采用 AWS Terrain Tiles Skadi。')
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 香港剩余爬升复核</title>
<style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:1080px;padding:30px 20px 48px;
font:16px/1.5 system-ui,sans-serif;background:#f1f5f4;color:#173844}}
header{{color:#146961;font-weight:700;letter-spacing:.05em}}
h1{{font-size:clamp(26px,4vw,36px);line-height:1.15;margin:12px 0}}
h2{{font-size:20px;margin:0}}p{{margin:10px 0}}.meta,footer,.head{{color:#4d626a}}
.meta{{margin:4px 0 12px;font-size:14px}}
input{{position:absolute;opacity:0}}label{{display:inline-block;margin:10px 5px 0 0;padding:8px 14px;
cursor:pointer;font-size:15px;font-weight:650;border-radius:7px;background:#dde7e7}}
input:checked+label{{background:#145960;color:white}}input:focus-visible+label{{outline:3px solid #b3621c}}
#primary:checked~.dense,#fine:checked~.main{{display:none}}
.total{{margin:14px 0;font-weight:550}}.total span{{display:inline-block}}.total strong{{font-size:25px;color:#155e63}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}}
article{{padding:18px 20px;background:white;border:1px solid #d7e0df;border-radius:12px}}
.line{{display:grid;grid-template-columns:.7fr .75fr 1fr 1.85fr;text-align:right;
font-variant-numeric:tabular-nums;border-top:1px solid #e8eeef;padding:8px 0;align-items:center}}
.head{{font-size:14px}}.line :first-child{{text-align:left}}i,b{{display:block;height:5px;border-radius:4px}}
i{{margin:4px 0 0 auto;width:90%;background:#e5efed}}b{{background:#198277}}.warn{{color:#a33b11}}
.warn b{{background:#b64518}}footer{{font-size:14px;margin-top:20px}}
@media(max-width:490px){{body{{padding:22px 10px}}article{{padding:14px 10px}}.line{{font-size:14px}}
label{{font-size:14px;padding:8px 10px}}.total{{font-size:14px}}}}
</style>
<header>FR255 Pro　/　香港地形</header><h1>剩余爬升核对</h1>
<p>选择参考剖面的采样间距。手表资源保持不变。高度单位为米，正值表示手表估计偏高。</p>
<input type="radio" name="step" id="primary" checked><label for="primary">约 25 米 · 主检查</label>
<input type="radio" name="step" id="fine"><label for="fine">约 5 米 · 加密</label>
{panel(results,'main')}{panel(results,'dense')}
<footer>色条表示绝对差占容差的比例，最高显示 100%。容差取参考值的 10% 和 30 米中较大者。按未舍入值判定。
<p>{source}参考采用香港特别行政区政府地政总署 5 米数码地形模型，可能包含植被和桥面。
数值对照不能代替独立实测、真机验收或现场导航。</p></footer></html>'''
