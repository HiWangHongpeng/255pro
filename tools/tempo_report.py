"""在本地比较同一组路线位置的快慢回放，不需要联网。"""
import json
from html import escape

from tools.ahead_trial import screenshot
from tools.crossing_report import uri
from tools.tempo_trial import TAGS, load_reference

NAMES = {'fast-map':'A · 先快后慢','slow-map':'B · 先慢后快'}


def pack(data, folder):
    rows,_ = load_reference(folder)
    points = {i:dict(meters=rows[i]['meters'],cell=rows[i]['cell'],views=[]) for i in data['indices']}
    for tag,speeds in TAGS.items():
        for speed in (1,3):
            current = data['runs'][tag]['passes'][str(speed)]
            for p in current['points']:
                shot = None if p['frame'] is None else uri(screenshot(folder,tag,p['frame']))
                unit = 'A' if tag=='fast-map' else 'B'
                label = f"{unit} · 每点 {speed} 秒 · 第 {speeds.index(speed)+1} 轮"
                points[p['index']]['views'].append(dict(**p,shot=shot,label=label))
    return points


def render(data,folder):
    rows,checks,exceptions = [],[],[]
    for tag,speeds in TAGS.items():
        run = data['runs'][tag]
        for speed in speeds:
            part = run['passes'][str(speed)]
            rows.append(f"""<tr><th>{NAMES[tag]}</th><td>{speed} 秒</td>
              <td>{part['target_screen']} / 18</td><td>{part['target_steps']} / 36</td>
              <td>{part['target_fit']} / 18</td><td>{part['screen']} / 52</td>
              <td>{part['fit']} / 52</td></tr>""")
        fit = run['activity']
        for f in run['unidentified']:
            if f['ms']<3000:
                continue
            raw = uri(screenshot(folder,tag,f['frame']))
            exceptions.append(f'''<figure><img width="260" height="260" src="{raw}" alt="未确认定位的画面">
              <figcaption>{NAMES[tag]} · 第 {f["frame"]} 帧 · {f["ms"]/1000:.3f} 秒</figcaption></figure>''')
        memory = data['memory'][tag]['max_displayed_kB']
        ram = '未全部识别' if memory is None else f'{memory:g} kB'
        checks.append(f"""<li>{NAMES[tag]}　{fit['positions']} 条位置，{fit['decoded']['laps']} 圈，
          最长定位间隔 {fit['max_gap_s']:g} 秒。内存栏最高读数 {ram}。</li>""")
    issues = '。'.join(map(escape,data['issues'])) or '自动核对无告警'
    values = json.dumps(dict(points=pack(data,folder),targets=data['targets']),
                        ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 18 处跨块位置复测</title>
<style>{STYLE}</style>
<main>
<header>FR255 PRO　 /　香港　 /　离线模拟器</header>
<h1>给地图多两秒，能看到哪些位置？</h1>
<p>上轮 18 个抽样位置只在原厂 FIT 中找到。这次把它们和前后相邻位置一起回放。两台模拟器使用同一普通字段，按相反顺序交换快慢。</p>
<div class="scroll"><table><thead><tr><th>模拟器</th><th>每点</th><th>目标画面</th><th>相邻切换</th>
<th>目标 FIT</th><th>全部画面</th><th>全部 FIT</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="note">每个目标检查进入、离开各一次。表中各行单独计数。记录在两轮之间插入一个固定分隔点，统计时剔除。</p>
<section>
<div class="head"><strong id="name"></strong><span id="meter"></span></div>
<div id="pick" aria-label="选择复测位置"></div>
<p class="note">绿色表示四轮都确认了画面和 FIT，橙色表示至少一轮缺少一种证据。点选数字切换目标。</p>
<nav><button data-step="-1">前一个位置</button><button data-step="0">目标位置</button><button data-step="1">后一个位置</button></nav>
<p id="location"></p>
<div id="views"></div>
</section>
<h2>如何读图</h2>
<p>每格取该轮首张带红点、与地图像素唯一匹配的表盘，时间范围为首末匹配采样。画面时刻从点击播放开始计，FIT 时刻从原厂启动计时开始计。时钟不同，不能直接相减测显示延迟。空位不插值。</p>
<ul>{''.join(checks)}</ul>
<p>{issues}。</p>
{''.join(exceptions)}
<p>输入为真实 GPX 抽点与合成时序。重复位置、跳跃和分隔点会影响里程、分圈和路线匹配提示。此处只核对地图和 FIT 中能否找到目标，无法验收真机续航、定位质量或导航进度。</p>
<footer>TrailArc · HK100 The Half　 /　AWS Terrain Tiles · Skadi<br>道路及山径 © OpenStreetMap contributors · ODbL · www.openstreetmap.org/copyright</footer>
</main>
<script>const data={values};{SCRIPT}</script></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f6f4;color:#142e30;font:16px/1.6 system-ui,sans-serif}
main{max-width:880px;margin:auto;padding:28px 18px}header,footer,.note{font-size:14px;color:#4b6466}
header{letter-spacing:1px;font-weight:700}footer{border-top:1px solid #cad6d4;padding:14px 0}
h1{font-size:clamp(22px,4vw,32px);line-height:1.32;margin-bottom:10px}h2{font-size:21px;margin-bottom:10px}
p{margin:8px 0 16px}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;text-align:center;font-size:14px;white-space:nowrap}
th,td{padding:8px;border-bottom:1px solid #c7d8d5}th:first-child{text-align:left}thead{background:#deebe8}
tbody tr:nth-child(2n+1){background:white}section{background:white;border-radius:14px;padding:22px;border:1px solid #c9d8d5}
.head{display:flex;justify-content:space-between;gap:8px;align-items:center;font-size:18px}button{cursor:pointer;border:1px solid transparent;font:inherit;border-radius:7px}
#pick{display:grid;grid-template-columns:repeat(18,1fr);gap:5px;margin-top:13px}
#pick button{background:#d5eee4;color:#12543d;min-height:36px;padding:0;font-weight:600}
#pick button.partial{background:#ffdfbb;color:#7a3703}#pick button[aria-pressed=true]{outline:2px solid #13383a;outline-offset:1px}
nav{display:flex;justify-content:center;gap:5px}nav button{background:#e7efed;color:#13383a;padding:6px 14px}
nav button[aria-pressed=true]{background:#14494a;color:white}#location{text-align:center;font-size:14px}
#views{display:grid;grid-template-columns:1fr 1fr;gap:12px}
article{background:#f3f6f4;padding:12px;border-radius:9px;text-align:center;font-size:14px}
article strong{display:block;margin-bottom:8px}article small{display:block;font-size:13px;line-height:1.6}
.frame{display:grid;place-items:center;aspect-ratio:1;background:#102226;color:white;max-width:260px;margin:0 auto 9px;overflow:hidden;border-radius:6px}
img{width:100%;image-rendering:pixelated}figure{margin:0 auto;text-align:center}
figure img{max-width:260px;height:auto;border-radius:8px}figcaption{color:#476263;font-size:14px}
@media(max-width:780px){#pick{grid-template-columns:repeat(9,1fr)}}
@media(max-width:520px){main{padding:16px 10px}section{padding:10px}article{padding:6px;font-size:12px}
#views{gap:5px}.head{font-size:16px}article small{font-size:12px}nav button{font-size:13px;padding:8px 5px}.note{font-size:13px}}
"""

SCRIPT = """
const get=id=>document.getElementById(id);
const controls=Array.from(document.querySelectorAll('nav button'));
let current=0;
function show(n,offset){
  current=n;
  const target=data.targets[n],i=target+offset,p=data.points[i];
  get('name').textContent='复测点 '+(n+1)+' / '+data.targets.length;
  get('meter').textContent=(data.points[target].meters/1000).toFixed(2)+' km';
  get('location').textContent='原路线第 '+(i+1)+' 段 · '+(p.meters/1000).toFixed(2)+' km · 块 ('+p.cell.join(', ')+')';
  Array.from(get('pick').children).forEach((btn,k)=>btn.setAttribute('aria-pressed',String(k===n)));
  controls.forEach(btn=>btn.setAttribute('aria-pressed',String(Number(btn.dataset.step)===offset)));
  get('views').replaceChildren();
  for (const v of p.views){
    const article=document.createElement('article');
    function add(tag,value){
      const node=document.createElement(tag);
      node.textContent=value;article.append(node);return node;
    }
    add('strong',v.label);
    const pic=add('div',v.shot?'':'未确认画面');
    pic.className='frame';
    if(v.shot){
      const img=new Image();img.alt=v.label+' 原始截图';img.src=v.shot;pic.append(img);
    }
    add('small',v.shot?'画面 '+(v.first_ms/1000).toFixed(3)+' 至 '+(v.last_ms/1000).toFixed(3)+' 秒 · '+v.frames+' 帧':'无匹配帧');
    add('small',v.saved_ms.length?'FIT '+v.saved_ms.map(t=>t/1000).join('、')+' 秒':'FIT 未确认');
    if(offset===0) add('small',v.both_steps?'前后切换均确认':'前后切换未全部确认');
    get('views').append(article);
  }
}
data.targets.forEach((id,n)=>{
  const btn=document.createElement('button');btn.textContent=n+1;
  if(data.points[id].views.some(v=>!v.shot||!v.saved_ms.length)) btn.className='partial';
  btn.onclick=()=>show(n,0);get('pick').append(btn);
});
controls.forEach(btn=>btn.onclick=()=>show(current,Number(btn.dataset.step)));
show(0,0);
"""
