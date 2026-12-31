"""将同一 GPX 位置的两张模拟器截图配对，生成单文件离线对照页。"""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path

from tools.ahead_trial import screenshot
from tools.route_label_trial import START


def pairs(report):
    views = []
    for slot in ('plain','map'):
        selected = {}
        for frame,_,sec,_,red,_,labels in json.loads((report/f'{slot}-frames.json').read_text()):
            if sec is not None and red:
                selected.setdefault(sec,(frame,sorted(item[2] for item in labels)))
        views.append(selected)
    for sec in sorted(views[0].keys() & views[1].keys()):
        yield sec,views[0][sec],views[1][sec]


def save(run,report,path):
    items = []
    for sec,old,new in pairs(report):
        entry = [sec,round((START+sec*5)/1000,3)]
        for slot,(frame,heights) in [('plain',old),('map',new)]:
            buf = BytesIO()
            screenshot(run,slot,frame).save(buf,format='PNG')
            entry.append([b64encode(buf.getvalue()).decode(),heights])
        items.append(entry)
    if not items:
        raise ValueError('找不到两版均能识别的同一位置')
    path.write_text(HTML.replace('@@DATA@@',json.dumps(items,separators=(',',':'))),encoding='utf-8')


HTML = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>西山 51 公里 · 等高线标注对照</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#f6f4ec;color:#102d33;font:16px/1.55 system-ui,sans-serif;max-width:720px;padding:24px}
header{color:#26665d;font-weight:650;font-size:14px}h1{font-size:clamp(24px,5vw,36px);margin:8px 0}
p{margin:6px 0 16px}.panel{background:#102d33;color:white;padding:18px;border-radius:18px}
section.stack{display:block}section.stack figure{width:100%}section.stack figure+figure{margin-top:18px}section{display:flex;gap:12px;justify-content:space-around;text-align:center}figure{margin:0;width:48%}
img{display:block;width:100%;max-width:260px;aspect-ratio:1;border-radius:50%;margin:12px auto}
output{color:#ffbc78;font-weight:650;font-variant-numeric:tabular-nums}
button{font:inherit;cursor:pointer;border:1px solid #6ba5a0;background:transparent;color:inherit;border-radius:9px;min-height:44px;padding:5px 12px}
button:disabled{opacity:.4;cursor:auto}input{width:100%;margin:8px 0 0;accent-color:#86e8d1;height:38px}
nav{display:flex;align-items:center;justify-content:space-between;gap:8px}#pos{text-align:center;font-size:14px}
footer{font-size:13px;color:#415b5d;border-top:1px solid #bdc9c6;margin-top:15px;padding:10px 0}a{color:inherit}
@media(max-width:500px){body{padding:14px;font-size:14px}.panel{padding:12px}button{padding:4px 8px}section{gap:8px}}
</style>
<header>FR255 PRO　/　北京西山　·　离线对照</header>
<h1>西山等高线标注对比</h1>
<p>左右均为普通版 FR255 模拟器截图。拖动滑块按路线位置查看，橙色数字是等高线海拔，红点表示模拟位置。</p>
<div class="panel">
<section id="photos">
<figure><figcaption>原路线包</figcaption><img id="old" alt="默认标注"><output id="a"></output></figure>
<figure><figcaption>优先沿路线标注</figcaption><img id="new" alt="沿线标注"><output id="b"></output></figure>
</section>
<input id="range" type="range" min="0" value="0" aria-label="对照位置">
<nav><button id="prev">上一处</button><div id="pos" aria-live="polite"></div><button id="next">下一处</button></nav>
</div>
<p id="note"></p>
<button id="size" aria-pressed="false">放大表盘</button>
<p>这里只展示 47.32 公里起的短段。每个位置取两版各自首次匹配的截图，略过无法配对的点。下方数值按完整数字图案核对，暂停时会给内存框留出位置。</p>
<footer>真实路网规划样本，速度为模拟输入，未实地确认通行。仅供开发对照。道路 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap 贡献者</a>，ODbL 1.0，Geofabrik 北京提取。高程来自 AWS Terrain Tiles Skadi。</footer>
<script>
const data=@@DATA@@;
const el=id=>document.getElementById(id),range=el('range');
range.max=data.length-1;
function render(n){
 const [sec,km,old,updated]=data[n];
 range.value=n;
 el('prev').disabled=n===0;el('next').disabled=n===data.length-1;
 el('pos').textContent=km.toFixed(3)+' 公里 · '+(n+1)+' / '+data.length;
 for(const [image,out,[png,h]] of [['old','a',old],['new','b',updated]]){
  el(image).src='data:image/png;base64,'+png;
  el(out).textContent=h.length?[...new Set(h)].map(v=>v+(h.filter(x=>x===v).length>1?'×'+h.filter(x=>x===v).length:'')).join('、')+' 米':'无完整数字';
 }
}
el('size').onclick=()=>{
 const active=el('photos').classList.toggle('stack');
 el('size').textContent=active?'恢复并排':'放大表盘';
 el('size').setAttribute('aria-pressed',String(active));
 el('photos').scrollIntoView();
};
range.oninput=()=>render(+range.value);
el('prev').onclick=()=>render(+range.value-1);
el('next').onclick=()=>render(+range.value+1);
const count=k=>data.filter(row=>row[k][1].length).length;
el('note').textContent='这 '+data.length+' 个相同位置中，原路线包有 '+count(2)+' 处显示完整数字，沿线版有 '+count(3)+' 处。';
render(Math.max(0,data.findIndex(row=>new Set(row[3][1]).size>=2)));
</script></html>"""


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run','report','path'):
        parser.add_argument(name,type=Path)
    save(**vars(parser.parse_args()))
