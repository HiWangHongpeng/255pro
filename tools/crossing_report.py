"""离线逐段核对普通数据字段、地图像素和 FIT 位置。"""
import base64
from html import escape
import io
import json

import numpy as np
from PIL import Image

from tools.ahead_trial import screenshot
from tools.crossing_trial import COLORS, NAMES, X, Y, load_reference


def uri(im):
    stream = io.BytesIO()
    im.save(stream,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode('ascii')


def pictures(folder, records, masks):
    palette = np.asarray([(0,0,0),*COLORS],dtype=np.uint8)
    for record,mask in zip(records,masks,strict=True):
        shot = None
        if record['frame'] is not None:
            shot = uri(screenshot(folder,'map',record['frame']))
        cx,cy = record['center']
        ref = palette[mask]
        lines = (((cx+X)%64==0)|((cy+Y)%64==0)) & (mask==0)
        ref[lines] = [48,75,94]
        yield dict(**record,shot=shot,reference=uri(Image.fromarray(ref)))


def render(data,folder):
    a = data['analysis']
    fit,memory = data['fit'],data['memory']
    rows,masks = load_reference(folder)
    count = len(rows)
    points = list(pictures(folder,a['points'],masks))
    start = next((i for i,p in enumerate(points) if p['fit']!=(p['frame'] is not None)),count//2)
    if start>0 and points[start]['frame'] is None:
        start -= 1
    labels = ['GPX 路线','DEM 等高线','OSM 山径','OSM 道路']
    stats = ''
    for key,name in zip(NAMES,labels,strict=True):
        group = a['colors'][key]
        none,one,two = group['edges']
        stats += (f'<tr><th>{name}</th><td>{group["comparable"]}</td>'
                  f'<td>{two}</td><td>{one}</td><td>{none}</td></tr>')
    peak = memory['max_displayed_kB']
    ram = '有未读样本' if peak is None else f'{peak:g} kB'
    warnings = '。'.join(map(escape,data['issues'])) or '自动复核未发现缺项'
    payload = json.dumps(points,separators=(',',':')).replace('<',r'\u003c')
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 香港跨块回放</title>
<style>{STYLE}</style>
<main>
<header>FR255 PRO　/　香港 51.71 km　/　断网模拟器</header>
<h1>地图跨块时，手表显示了什么？</h1>
<p>在原路线的每一段连续同块轨迹中选一个位置。用一秒一步的合成时序回放，分别核对屏幕和保存的 FIT。原路线长度不代表这次跳点回放的里程。</p>
<section class="stats">
<div>画面命中<b>{a['screen']} / {count}</b></div><div>相邻段切换<b>{a['steps']} / {count-1}</b></div>
<div>FIT 命中<b>{a['fit']} / {count}</b></div><div>状态栏最高读数<b>{ram}</b></div>
</section>
<article>
<div class="title"><strong id="point"></strong><span id="km"></span></div>
<div id="strip" aria-hidden="true"></div>
<input type="range" min="0" max="{count-1}" value="{start}" id="select" aria-label="切换路线位置">
<div class="buttons"><button id="prev">上一段</button><button id="diff">下一处差异</button><button id="next">下一段</button></div>
<div class="detail">
<div class="watch"><img alt="首次匹配的原始画面" id="shot" width="260" height="260">
<span id="empty" hidden>没有可辨认的定位画面</span></div>
<div class="side">
<strong id="match"></strong>
<p id="info"></p>
<div class="bands">
<small>编译前的地图　蓝灰线标出块边界</small>
<img id="ref" alt="参考像素">
<small>同一区域的实测像素</small>
<canvas id="actual" width="217" height="82"></canvas>
</div></div></div>
<p class="key"><i></i> 画面与 FIT 均命中　<i class="screen"></i> 仅画面　<i class="fit"></i> 仅 FIT　<i class="none"></i> 均未命中</p>
</article>
<h2>接缝两侧有多少同色像素？</h2>
<p>每个已辨认位置只取首帧。在分块交界处统计跨界的同色相邻像素对，包含斜向。高程标注、箭头等会遮住底图，单侧或两侧未见都需要结合画面判断。</p>
<table><thead><tr><th>图层</th><th>可比位置</th><th>两侧可见</th><th>单侧</th><th>均未见</th></tr></thead>
<tbody>{stats}</tbody></table>
<p>可比位置要求参考区域内该色至少有 20 像素。右侧三列按所有已识别位置的像素对计数。屏幕取中部 217 × 82 区域，评分时排除中心半径 7 像素。</p>
<h2>记录与限制</h2>
<p>共采样 {data['frames']} 帧，{a['with_red']} 帧带红点，其中 {a['unrecognized']} 帧无法唯一匹配。
FIT 含 {fit['fixes']} 条计时内位置，按 1 米内唯一匹配计入。记录中有 {len(fit['decoded']['actions']['distance'])} 次自动距离分圈。
按模拟器的整数经纬度重新投影后，{fit['semicircle_matches']} 个抽样坐标与 FIT 精确一致。</p>
<p>{warnings}。最长定位间隔 {fit['max_gap_s']:g} 秒。</p>
<p>只有模拟器证据。读数单位沿用 SDK 状态栏，未测瞬时峰值。时间从点击播放起算，不能据此推算真机定位延迟、续航或长时间记录可靠性。</p>
<footer>TrailArc · HK100 The Half　/　AWS Terrain Tiles · Skadi<br>道路及山径 © OpenStreetMap contributors · ODbL · www.openstreetmap.org/copyright</footer>
</main>
<script>const points={payload};{SCRIPT}</script></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f3;color:#102f30;font:16px/1.6 system-ui,sans-serif}
main{max-width:910px;margin:auto;padding:30px 18px}header,footer,small,.key{font-size:13px;color:#456366}
header{letter-spacing:1.2px;font-weight:700}footer{padding-top:15px;border-top:1px solid #cbd8d4}
h1,h2{line-height:1.28;margin:18px 0 10px}h1{font-size:clamp(24px,4vw,34px)}h2{font-size:22px;margin-top:30px}
p{margin:10px 0 20px}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:20px;font-size:14px}
b{display:block;color:#006756;font-size:22px}article{background:white;border:1px solid #cbd8d4;border-radius:15px;padding:20px}
.title,.buttons{display:flex;align-items:center;justify-content:space-between;gap:5px}.title{font-size:18px}
input{width:100%;margin:0;accent-color:#123e40;height:25px;cursor:pointer}
button{font:inherit;color:white;background:#174949;border:none;border-radius:8px;cursor:pointer;padding:7px 15px}
button:disabled{opacity:.45;cursor:default}#strip{display:flex;height:16px;margin:15px 7px 0}#strip i{flex:1;min-width:0}
i{display:inline-block;background:#188478;width:10px;height:10px}#strip i{height:100%}
.screen{background:#cb640d}.fit{background:#8562bc}.none{background:#b32243}#strip .here{outline:2px solid black;z-index:1}
.detail{display:grid;grid-template-columns:260px 1fr;align-items:center;gap:25px;margin:24px auto 10px;max-width:730px}
.watch{background:#0d191c;aspect-ratio:1;display:grid;place-items:center;color:white;border-radius:10px;overflow:hidden}
img,canvas{width:100%;height:auto;image-rendering:pixelated}.side p{margin:6px 0;font-size:14px}.bands small{display:block;margin-top:4px}
.key{margin:12px auto 0;text-align:center}table{border-collapse:collapse;text-align:right;width:100%;font-size:14px}
th,td{padding:9px 4px;border-bottom:1px solid #cbdbd8}th:first-child{text-align:left}
@media(max-width:650px){main{padding:20px 12px}.stats{grid-template-columns:repeat(2,1fr)}
article{padding:12px}.detail{display:block;margin-top:15px}.watch{max-width:260px;margin:0 auto 15px}
button{padding:9px;font-size:14px}.title{font-size:16px}table{font-size:12px}th,td{padding:7px 2px}}
"""

SCRIPT = """
const get = id => document.getElementById(id), slider=get('select'), shot=get('shot');
const bar=get('strip'),ctx=get('actual').getContext('2d');
const gaps=[];
points.forEach((p,i)=>{
  const mark=document.createElement('i');
  mark.className=p.shot ? (p.fit?'both':'screen') : (p.fit?'fit':'none');
  if (!p.fit||!p.shot) gaps.push(i);
  bar.append(mark);
});
function show(i){
  const p=points[i];
  slider.value=i;
  get('point').textContent='第 '+(i+1)+' / '+points.length+' 段';
  get('km').textContent=(p.meters/1000).toFixed(2)+' km';
  get('prev').disabled=i===0;
  get('next').disabled=i===points.length-1;
  get('diff').disabled=!gaps.length;
  Array.from(bar.children).forEach((node,n)=>node.classList.toggle('here',n===i));
  get('match').textContent=(p.shot?'画面已匹配':'画面未确认')+'　'+(p.fit?'FIT 已匹配':'FIT 未确认');
  get('info').textContent='原点号 '+p.point+' · 块 ('+p.cell.join(', ')+')'+
    (p.shot?' · '+(p.first_ms/1000).toFixed(3)+' 秒 · 匹配分 '+p.score.toFixed(3):'');
  get('ref').src=p.reference;
  get('empty').hidden=!!p.shot;
  shot.hidden=!p.shot;
  ctx.fillStyle='#151d22';ctx.fillRect(0,0,217,82);
  if (p.shot) {
    shot.onload=()=>{if (Number(slider.value)===i) ctx.drawImage(shot,22,78,217,82,0,0,217,82)};
    shot.src=p.shot;
  } else {shot.onload=null;shot.removeAttribute('src')}
}
slider.oninput=()=>show(Number(slider.value));
get('prev').onclick=()=>show(Number(slider.value)-1);
get('next').onclick=()=>show(Number(slider.value)+1);
get('diff').onclick=()=>show(gaps.find(i=>i>Number(slider.value))??gaps[0]);
show(Number(slider.value));
"""
