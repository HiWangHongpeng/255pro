"""将相同 GPS 输入下的北京各版手表画面并列，可断网查看。"""
from base64 import b64encode
from pathlib import Path
import json

from tools.beijing_trial import SITES,HOLD
from tools.beijing_hd import Detail

NAMES = {'full':'全市四米版','hd':'城区增强版','standard':'全市标准版','lite':'精简版'}


def render(inputs):
    buttons,views,css = [],[],[]
    reports = []
    for name,folder in inputs:
        summary = json.loads((folder/'trial.json').read_text())
        data = json.loads((folder/'report.json').read_text())
        if len(summary['sites'])!=len(SITES):
            raise ValueError('地区抽样数量不一致')
        reports.append((name,folder,summary,data))
    default='密云' if any(name=='full' for name,*_ in reports) else '东城'
    for i,(site,lon,lat) in enumerate(SITES):
        selected = ' checked' if site==default else ''
        buttons.append(f'<input name="site" type="radio" id="s{i}"{selected}><label for="s{i}">{site}</label>')
        css.append(f'#s{i}:checked ~ #p{i}'+'{display:flex}')
        figures = []
        for name,folder,summary,data in reports:
            point=summary['sites'][i]
            if point['name']!=site or point['frame']!=(i*HOLD+4)*4:
                raise ValueError('抽样位置与编号不一致')
            src = b64encode((folder/f'bj-{i:02}.png').read_bytes()).decode('ascii')
            mpp=4 if 'detail' in data and Detail().includes(lon,lat,155) else data['mpp']
            label=NAMES[name]
            verified=point['red'] and point['match'] is not None and point['match']>=.90
            status=f"起播后 {point['ms']/1000:.3f} 秒" if verified else '画面未确认'
            figures.append(f'<figure><figcaption>{label}</figcaption><img width="260" height="260" '
                           f'alt="{site} · {label}模拟器截图" src="data:image/png;base64,{src}">'
                           f'<b>约 {mpp} 米 / 像素</b><small>整屏约 {mpp*.26:.2f} 公里 · {status}</small></figure>')
        views.append(f'<section id="p{i}">'+''.join(figures)+'</section>')
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FR255 Pro 北京 · 试跑地图</title>
<style>*{box-sizing:border-box}body{max-width:978px;margin:auto;padding:24px 12px 42px;
font:16px/1.65 system-ui,sans-serif;color:#153a42;background:#eef3ef}
h1{font-size:28px;margin:8px 0}header{color:#165e52;font-weight:bold;letter-spacing:.1em}
input{opacity:0;position:absolute;width:1px;height:1px}
label{padding:5px 12px;background:white;display:inline-block;margin:3px;border:1px solid #93b7b3;
border-radius:8px;cursor:pointer}input:checked+label{color:white;background:#006659}
input:focus-visible+label{outline:3px solid #a15e00}
section{margin:16px 0;display:none;flex-wrap:wrap;justify-content:space-evenly;
background:#101a21;color:white;gap:24px 8px;border-radius:14px;padding:20px 4px}
figure{margin:0;text-align:center}figcaption{font-size:18px;font-weight:650}
small,img{display:block;color:#b3cbcf;margin:6px auto}small{font-size:13px}
footer{font-size:14px;color:#446164}a{color:#006659}.legend{display:flex;flex-wrap:wrap;background:#101a21;
border-radius:8px;gap:6px 17px;color:white;padding:12px 16px}
.legend i{margin-right:6px;display:inline-block;width:12px;height:12px}
"""+''.join(css)+"""</style><header>FR255 PRO BJ · 北京</header>
<h1>同一位置，手表能看清哪些路？</h1>
<p>选择一个测试点，比较 FR255 模拟器实际显示的道路、步道和地形。每个区只抽取一个位置，另有香山与中轴。上北下南，红点是模拟定位。</p>
"""+''.join(buttons+views)+"""
<div class="legend"><span><i style="background:#fa0"></i>主干路</span>
<span><i style="background:white"></i>次干路</span><span><i style="background:#aaa"></i>支路</span>
<span><i style="background:#0a5"></i>步道及小径</span><span><i style="background:#a50"></i>等高线</span>
<span><i style="background:#05a"></i>水系</span><span><i style="background:#0ff"></i>近期位置</span></div>
<p>系统每 5 秒切换测试地点。青色点是之前经过的位置，无需预设 GPX。屏幕中出现的时间和内存数字来自模拟活动。图中道路不代表开放、可步行或可通行。</p>
<footer>仅用于对照，不能替代户外验证。© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap 贡献者</a>，ODbL，提取自 Geofabrik。高程来自 AWS Terrain Tiles Skadi。</footer></html>"""


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--compare-full',action='store_true')
    args=parser.parse_args()
    root = Path('docs/measurements/beijing')
    names=('full','hd','standard') if args.compare_full else ('hd','standard','lite')
    files = [(name,root/name) for name in names if (root/name/'trial.json').exists()]
    if args.compare_full and len(files)!=3:
        raise ValueError('需要完整的全市四米版、城区增强版和标准版画面')
    if not files:
        raise ValueError('缺少北京包的模拟器记录')
    args.output.write_text(render(files),encoding='utf-8')
