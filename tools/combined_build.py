"""同一个字段使用北京四米底图和一条 GPX。只在临时目录中组合资源。"""
import json
import xml.etree.ElementTree as ET
import shutil

from bundle import PROJECT
from tools.beijing_resources import check


def interval_for(info):
    from tools.beijing import palette_for
    interval=info['dem']['interval_m']
    if (info['mpp']!=4 or 'detail' in info or interval not in (20,40)
            or info['palette']!=palette_for(interval)):
        raise ValueError('合并导航需要北京全市四米底图及匹配的 20 或 40 米等高距配色')
    return interval


def compatible(info,report):
    refs=report['inputs']
    if interval_for(info)!=report['interval_m'] or report['scale_m']!=4:
        raise ValueError('底图与路线的网格或等高距不同')
    if (info['pbf']!=refs.get('beijing.osm.pbf') or info['polygon']!=refs.get('beijing.poly')
            or any(info['dem']['tiles'].get(k)!=v for k,v in refs.items() if k.endswith('.hgt.gz'))):
        raise ValueError('路线与全市底图的路网、范围或高程来源不一致')


def coverage(folder,bounds):
    """逐块核对完整制图框，包括 GPX 走廊和外侧缓冲区。"""
    from tools.beijing import Grid
    west,south,east,north=bounds
    grid=Grid(4)
    x0,y0=grid.point(west,north)
    x1,y1=grid.point(east,south)
    if not (0<=x0<=x1<grid.cols*grid.side and 0<=y0<=y1<grid.rows*grid.side):
        raise ValueError('制图框越出北京四米网格')
    keys={y*grid.cols+x for y in range(y0//grid.side,y1//grid.side+1)
          for x in range(x0//grid.side,x1//grid.side+1)}
    tiles=folder/'tiles'
    present={int(b.get('id')[1:]) for b in ET.parse(tiles/'bitmaps.xml').getroot()}
    if keys-present or not all((tiles/f'b{k}.png').is_file() for k in keys):
        raise ValueError('北京四米底图在路线外接框内缺块')
    return sorted(keys)


def combine(folder,work,report,tiles,params,route,dem):
    from maps import export
    info=json.loads((folder/'report.json').read_text())
    compatible(info,report)
    layer=work/'base'
    for name in ('generated','tiles'):
        shutil.copytree(folder/name,layer/name)
    signature=check(layer,info)
    coverage(layer,report["bounds"])
    generated=work/'build'
    # 保留走廊的原始预览和覆盖检查。安装时只使用导航矢量、爬坡数据与高程标签。
    shutil.rmtree(generated/'tiles')
    export(params,tiles,route,dem,generated,overlay=True)
    shutil.copyfile(layer/'generated/Beijing.mc',generated/'generated/Beijing.mc')
    return dict(resource_sha256=signature,tiles=info['tiles'],mpp=info['mpp'],
                interval_m=info['dem']['interval_m'],overlay_segments=report['layers']['route'])


def configure(work,env):
    shutil.copyfile(PROJECT/'tools/combined/Entry.mc',work/'field/Entry.mc')
    (work/'field.jungle').write_text('project.manifest = field.xml\nbase.sourcePath = source;field;build/generated\n'
                                    'base.resourcePath = resources;build/tiles;base/tiles\n')
    options=env.get('JAVA_TOOL_OPTIONS','')
    if '-Xmx' not in options:
        env['JAVA_TOOL_OPTIONS']=options+' -Xmx14g'
