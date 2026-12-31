"""将经过核对的两台 FR255 模拟器画面并排显示，页面不加载远程资源。"""
from base64 import b64encode
import json
from pathlib import Path

from tools.beijing_fault import verify

STAGES=[
    (0,'正常定位','同一位置，比较两块表的红点、道路和比例尺。'),
    (1,'增强图缺一块','故障组改用全市底图。看底部比例尺从 200 m 改为 500 m，红点应仍在同一地理位置。'),
    (2,'边缘缺图','定位所在图块仍可用。画面上方提醒附近底图不完整。'),
    (3,'中心缺图','不再叠加红点、轨迹或比例尺。此时只应参考原厂活动计时。'),
    (4,'重新进入有图区域','全市底图和定位恢复。此前的轨迹点不会跨过缺图区域连线。'),
    (5,'加载异常','测试程序在读取全市图块时主动抛出异常。此后关闭地图，保留原厂计时。'),
    (6,'暂停中','观察原厂暂停期间的时间读数。'),
    (8,'恢复运动','原厂计时继续前进。本次活动内不会反复重试发生异常的加载操作。'),
    (17,'接近结束','临近保存时复核原厂计时和地图状态。')
]


def render(folder):
    result=json.loads((folder/'report.json').read_text())
    verify(result)
    buttons=[]
    css=[]
    stages=[]
    for i,title,help_text in STAGES:
        site=result['sites'][i]
        checked=' checked' if i==1 else ''
        buttons.append(f'<input type="radio" name="step" id="b{i}"{checked}>'
                       f'<label for="b{i}">{site["frame"]//4} 秒 · {title}</label>')
        css.append(f'#b{i}:checked ~ #s{i}{{display:block}}')
        figures=[]
        for key,name in [('map','正常组'),('fault','故障组')]:
            data=b64encode((folder/f'{key}-{i:02}.png').read_bytes()).decode()
            figures.append(f'<figure><figcaption>{name} · {site[key]["ms"]/1000:.2f} 秒</figcaption>'
                           f'<img width="260" height="260" alt="{name} {site["name"]}" src="data:image/png;base64,{data}"></figure>')
        stages.append(f'<section id="s{i}"><h2>{site["name"]} · {title}</h2><p>{help_text}</p>'
                      f'<div class="compare">{"".join(figures)}</div></section>')
    rows=[]
    for slot,label in [('map','正常组'),('fault','故障组')]:
        d=result[slot]
        rows.append(f'<tr><th>{label}</th><td>{d["fit"]["timer_gps"]}</td><td>{d["fit"]["max_gap_s"]:g} 秒</td>'
                    f'<td>{d["memory"]["max_displayed_kB"]} kB</td></tr>')
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>北京离线地图 · 故障对照</title>
<style>*{box-sizing:border-box}body{background:#eef3f1;color:#173737;font:16px/1.6 system-ui,sans-serif;
max-width:860px;margin:0 auto;padding:22px 12px 48px}
header{color:#056758;font-size:14px;font-weight:bold;letter-spacing:.08em}
h1{font-size:clamp(22px,4vw,32px);margin:6px 0}h2{margin:5px 0;font-size:20px}p{margin:6px 0 14px}
label{display:inline-block;border-radius:8px;border:1px solid #98bcb2;background:white;
padding:7px 12px;margin:3px;cursor:pointer}input{opacity:0;position:absolute;width:1px;height:1px}
input:checked+label{background:#00665a;color:white}input:focus-visible+label{outline:3px solid #b76c00}
section{display:none;background:#10262e;color:#eaf9f5;padding:14px;
margin:18px 0;border-radius:15px}section p{color:#b9d4cf}
.compare{display:flex;justify-content:space-evenly;flex-wrap:wrap;gap:14px}
figure{margin:0;text-align:center}img{display:block;margin:6px auto}
table{background:white;width:100%;border-collapse:collapse;font-size:14px;table-layout:fixed}
th,td{text-align:center;border-bottom:1px solid #b6ccc7;padding:9px 2px}
footer{font-size:14px;color:#426269}a{color:#006358}
"""+''.join(css)+"""</style><header>FR255 PRO BJ · 北京</header><h1>地图加载失败后，原厂计时还在走吗？</h1>
<p>两台断网模拟器同时回放 96 秒。选一个时刻比较画面。标题旁的秒数从 GPX 起播算起，表盘上显示的是活动净计时。</p>
"""+''.join(buttons+stages)+"""<h2>原厂模拟活动</h2><table>
<thead><tr><th>字段</th><th>计时内定位数</th><th>最长间隔</th><th>内存最高读数</th></tr></thead><tbody>
"""+''.join(rows)+"""</tbody></table>
<p>两份 FIT 均保存成功，CRC 和双解码时序核对通过，均记录手动分圈、暂停和恢复。跨区跳点输入不能测量真实跑步的记录质量。内存每秒采样四次。</p>
<footer>测试模拟可捕获异常，无法保证内存耗尽、设备重启或断电时的记录。真机验收待完成。<br>
地图 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap 贡献者</a>，ODbL，提取自 Geofabrik。高程来自 AWS Terrain Tiles Skadi。</footer></html>"""


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--source',type=Path,default=Path('docs/measurements/beijing/protection'))
    args=parser.parse_args()
    args.output.write_text(render(args.source),encoding='utf-8')
