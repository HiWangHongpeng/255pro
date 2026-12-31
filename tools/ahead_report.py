"""把两份程序各 84 张模拟器截图并列展示，导出可断网浏览的单文件。"""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path

from tools.ahead_trial import SECONDS, screenshot


def frames(folder,target):
    images = []
    for second in range(SECONDS):
        png = BytesIO()
        screenshot(folder,target,second).save(png,format='PNG')
        images.append('data:image/png;base64,'+b64encode(png.getvalue()).decode('ascii'))
    return images


def render(folder,report):
    data = {}
    for key in ('field','app'):
        rows = report[key]['frames']
        if [row['second'] for row in rows]!=list(range(SECONDS)):
            raise ValueError('回放画面或记录不完整')
        data[key] = dict(frames=frames(folder,key),times=[int(r['ms']) for r in rows],
                         marked=[bool(r['yellow']) for r in rows])
    return PAGE.replace('/*DATA*/',json.dumps(data,separators=(',',':')))


PAGE = '''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 弯道方向实测</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:30px 18px 50px;max-width:860px;color:#173443;
font:16px/1.65 system-ui,sans-serif;background:#f4f6f4}
header{font-size:13px;font-weight:700;color:#026c64;letter-spacing:.1em}
h1{font-size:clamp(24px,4vw,34px);margin:10px 0}p{margin:.45em 0}
main{background:#112d36;color:#f7fcff;border-radius:18px;padding:18px;margin:18px 0 14px}
section{display:grid;grid-template-columns:1fr 1fr;gap:14px;text-align:center}
figure{margin:0;min-width:0}figcaption{font-weight:700}
img{display:block;width:100%;max-width:260px;height:auto;aspect-ratio:1;margin:10px auto;border-radius:50%}
code,output{font:600 16px/1.5 system-ui;font-variant-numeric:tabular-nums}
code{font-size:14px;color:#c6dadd}output{color:#ffe34d;min-width:78px;text-align:center}
label{display:flex;align-items:center;gap:16px;border-top:1px solid #47606b;padding-top:14px;margin-top:14px}
input{flex:1;min-width:0;cursor:pointer;accent-color:#ffe34d;min-height:30px}
nav{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0}
button{font:600 14px/1.6 system-ui;color:#17485a;border:1px solid #bfd3d7;background:white;
padding:7px 11px;border-radius:8px;cursor:pointer}
button[aria-pressed=true]{background:#09685e;border-color:#09685e;color:white}
button:hover{border-color:#196757}button:focus-visible,input:focus-visible{outline:3px solid #f89c33}
aside{padding:12px 14px;border-left:4px solid #158677;background:#e4f2ed}
footer{font-size:13px;color:#496575;margin-top:16px}
@media(max-width:520px){body{padding:16px 10px}main{padding:12px 8px}section{gap:6px}
button{padding:6px 9px}code{font-size:12px}figcaption{font-size:15px}output{min-width:56px}}
</style>
<header>FR255 PRO　/　香港　·　断网模拟器</header>
<h1>沿着青线，该往哪边走？</h1>
<p>红点标出当前位置。亮黄色箭头沿 GPX 的前进方向绘制，地图上方为北。拖动时间轴或选择下方操作，对照同一弯道的两块屏幕。</p>
<main>
<section>
<figure><figcaption>原厂活动 · 地图字段</figcaption><img id="field" width="260" height="260" alt="数据字段模拟器画面"><code id="fieldNote"></code></figure>
<figure><figcaption>独立看图应用</figcaption><img id="app" width="260" height="260" alt="独立应用模拟器画面"><code id="appNote"></code></figure>
</section>
<label><output id="clock" for="seek"></output><input id="seek" type="range" min="0" max="83" value="21" aria-label="回放秒数"></label>
</main>
<nav aria-label="关键画面">
<button data-t="7">初始跟随</button><button data-t="21">2× 放大</button><button data-t="31">暂停与 4×</button>
<button data-t="41">恢复与东移</button><button data-t="50">向南平移</button>
<button data-t="61">回中跟随</button><button data-t="81">输入结束</button>
</nav>
<aside id="note"></aside>
<footer>左右分别取自两次断网模拟器运行。各自从点击播放开始计时，每秒截一张，画面下方标出采样时刻。箭头识别仅检查画面中央的亮黄色像素。按键时间为计划值，可能晚一帧才看到变化。<br>
路线取自香港 51.71 公里样本的第 6.700–6.984 公里，时间与速度为合成输入。画面无法证明真机性能或山径可通行。<br>
道路与山径 © OpenStreetMap contributors · ODbL · openstreetmap.org/copyright　高程来自 AWS Terrain Tiles Skadi</footer>
<script>
const data=/*DATA*/;
const seek=document.querySelector('#seek');
const buttons=document.querySelectorAll('button');
function show(){
 const n=Number(seek.value);
 document.querySelector('#clock').textContent=n+' / 83 秒';
 for(const k of ['app','field']){
   const o=data[k];
   document.getElementById(k).src=o.frames[n];
   document.getElementById(k+'Note').textContent=(o.times[n]/1000).toFixed(2)+' 秒 · '+(o.marked[n]?'有箭头':'未检出箭头');
 }
 for(const b of buttons)b.setAttribute('aria-pressed',String(Number(b.dataset.t)===n));
 const field=n<13?'正在计时':n<26?'已按手动分圈':n<35?'已按暂停，暂停期间隐藏导航提示':'已按恢复，继续跟随';
 const app=n<11?'1× 跟随':n<23?'2× 跟随':n<38?'4× 跟随':n<47?'向东平移，底图固定':n<53?'向南平移，底图固定':'按 BACK 后回中，保留 4×';
 document.querySelector('#note').textContent=n>=72?'位置输入已结束。两种程序按各自收到的位置状态隐藏箭头和红点。原厂活动在第 84 秒停止。':'原厂活动'+field+'。独立应用'+app+'。';
}
seek.addEventListener('input',show);
for(const b of buttons)b.addEventListener('click',()=>{seek.value=b.dataset.t;show()});
show();
</script></html>'''


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    report = json.loads((args.folder/'report.json').read_text())
    args.output.write_text(render(args.folder,report),encoding='utf-8')
