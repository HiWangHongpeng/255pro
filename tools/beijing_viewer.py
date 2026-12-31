"""将全市四米版真实图块封入单个离线 HTML，浏览器只解码当前视野。"""
from base64 import b64encode
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from tools.beijing import Grid
from tools.beijing_resources import check
from tools.beijing_trial import SITES


def examples(path):
    # 仅在明确选择时嵌入已公开的两条 OSM 样例，个人 GPX 留在浏览器内。
    if path is None:
        return []
    from bundle import digest,PROJECT
    from maps import tracks
    records=[]
    for key,name in [('xishan','西山三峰'),('ring','环二环北段')]:
        sample=path/(key+'.gpx')
        info=PROJECT/'docs/measurements/beijing/combined'/key/'package.json'
        if digest(sample)!=json.loads(info.read_text())['gpx']:
            raise ValueError('仅可嵌入与公开样本校验值一致的 GPX')
        records.append([name,next(tracks(sample))])
    return records


def preview_keys(grid,sites,routes):
    # 每个样点与演示路线点都预留一圈邻块。预览不改变 IQ 的范围。
    positions = [p[1:] for p in sites]
    for _,track in routes:
        positions.extend(track)
    result = set()
    for lon,lat in positions:
        x,y = grid.point(lon,lat)
        i,j = x//grid.side,y//grid.side
        for r in range(max(0,j-1),min(grid.rows,j+2)):
            for c in range(max(0,i-1),min(grid.cols,i+2)):
                result.add(r*grid.cols+c)
    return result


def build(folder,out,samples=None,*,course=None,keep=None,compact=False):
    info=json.loads((folder/'report.json').read_text())
    if (info['mpp'],info['tile_size'])!=(4,768) or 'detail' in info:
        raise ValueError('只接受全市四米图')
    signature=check(folder,info)
    if info.get('resource_sha256')!=signature:
        raise ValueError('缺少匹配的地图校验值')
    tiles=folder/'tiles'
    sources=ET.parse(tiles/'bitmaps.xml').getroot()
    g=Grid(4)
    config=dict(west=info['west'],north=info['north'],sx=g.sx,sy=g.sy,cols=g.cols,rows=g.rows,
                side=g.side,sites=SITES,sha256=signature,examples=examples(samples))
    template=Path(__file__).with_suffix('.html').read_text()
    if 'labels' in info and not course:
        example=('西山 · 海拔标注',116.0256578,40.06533395)
        config['sites']=[*SITES,example]
        if compact:
            config['sites']=[SITES[0],SITES[16],example]
            keep=preview_keys(g,config['sites'],config['examples'])
            template=template.replace('全市四米地图','北京局部预览').replace('拖动底图，',
                '仅含东城、香山、西山标注样点及所选示例路线附近的图块。拖动底图，')
        config['start']=len(config['sites'])-1
    elif compact:
        raise ValueError('轻量预览仅支持北京海拔标注自由看图版')
    if course:
        config['course']=course
        template=template.replace('全市四米地图','西山 51 公里 · 爬坡预览')
        template=template.replace('<!--COURSE-->',Path(__file__).with_name('west_panel.html').read_text())
    interval=info['dem']['interval_m']
    legend=f'棕色为 {interval} 米等高线'
    if interval==20:
        legend+='，每 100 米用浅橙色加亮'
    if 'labels' in info:
        from bundle import digest
        path=folder/'labels.json'
        if digest(path)!=info['labels']['index']:
            raise ValueError('百米线标注索引与底图不符')
        labels=config['labels']={}
        for key,x,y,height,left,top,_ in json.loads(path.read_text())['rows']:
            if keep is None or key in keep:
                labels.setdefault(key,[]).append([x,y,height,left,top])
        legend+='，浅橙色数字为对应等高线的海拔（米）'
    template=template.replace('<!--RELIEF-->',legend)
    start,end=template.replace('/*CONFIG*/',json.dumps(config,ensure_ascii=False)).split('<!--TILES-->')
    with out.open('w',encoding='utf-8') as f:
        f.write(start)
        for item in sources:
            if keep is not None and int(item.attrib['id'][1:]) not in keep:
                continue
            text=b64encode((tiles/item.attrib['filename']).read_bytes()).decode('ascii')
            f.write(f'<script type="text/plain" id="{item.attrib["id"]}">{text}</script>\n')
        f.write(end)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--samples',type=Path,help='仅内置已核对的环二环与西山 GPX，指定包含这两个样本的目录')
    p.add_argument('--compact',action='store_true',help='仅嵌入标注样点、城区与示例 GPX 附近图块')
    args=p.parse_args()
    build(args.folder,args.out,args.samples,compact=args.compact)
