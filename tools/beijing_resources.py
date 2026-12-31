"""导出前核对北京位图、清单和分块索引。不会改动已有地图或签名。"""
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image
from PIL.ImageColor import getrgb

from resource_index import lookup


def module(grid,cols,rows,side,keys,*,detail=None):
    from tools.beijing import WEST,NORTH
    left=top=dx=dy=0.0
    width=height=offset=0
    if detail is not None:
        from tools.beijing_hd import LEFT,TOP,OFFSET
        left,top=getattr(detail,'west',LEFT),getattr(detail,'north',TOP)
        dx,dy=detail.sx,detail.sy
        width,height,offset=detail.cols*side,detail.rows*side,OFFSET
    constants=f'''module Beijing {{
 const WEST={WEST}d;
 const NORTH={NORTH}d;
 const SX={grid.sx}d;
 const SY={grid.sy}d;
 const COLS={cols};
 const ROWS={rows};
 const SIZE={side};
 const MPP={grid.mpp};
 const LEFT={left}d;
 const TOP={top}d;
 const DETAIL_X={dx}d;
 const DETAIL_Y={dy}d;
 const WIDTH={width};
 const HEIGHT={height};
 const OFFSET={offset};
'''
    return constants+lookup('tile',[(k,f'Rez.Drawables.b{k}') for k in keys])+'}\n'


def check_file(path,side,palette):
    # verify 检查 PNG 块校验，重新打开后实际解码，排除压缩数据和索引异常。
    try:
        with Image.open(path) as image:
            if image.format!='PNG' or image.mode!='P' or image.size!=(side,side):
                raise ValueError('图块尺寸或格式不符')
            image.verify()
        with Image.open(path) as image:
            if (image.getpalette()[:len(palette)]!=palette or image.getextrema()[1]>=len(palette)//3
                    or 'transparency' in image.info):
                raise ValueError('颜色表或像素索引不符')
    except (OSError,ValueError,SyntaxError) as error:
        raise ValueError(f'地图资源不可用 {path.name} · {error}') from error


def check(folder,info=None):
    from tools.beijing import Grid,palette_for
    from tools.beijing_hd import Detail,OFFSET,SIDE
    if info is None:
        info=json.loads((folder/'report.json').read_text())
    dest=folder/'tiles'
    colors=palette_for(info.get('dem',{}).get('interval_m'))
    grid=Grid(info['mpp'])
    city=Detail() if 'detail' in info else None
    if city and grid.mpp==4:
        from tools.beijing_center import Center
        city=Center()
        if info['detail']!=city.description():
            raise ValueError('二米中心城坐标或覆盖不一致')
    side=SIDE if city and grid.mpp==12 else grid.side
    cols=(grid.cols*grid.side+side-1)//side
    rows=(grid.rows*grid.side+side-1)//side
    if (info['cols'],info['rows'],info['tile_size'])!=(cols,rows,side) or info['palette']!=colors:
        raise ValueError('报告与地图网格或颜色表不一致')
    root=ET.parse(dest/'bitmaps.xml').getroot()
    if root.tag!='drawables' or len(root)!=info['tiles'] or not 1<=len(root)<=2046:
        raise ValueError('地图资源数与报告或设备限制不符')
    keys=set()
    for item in root:
        name=item.get('id','')
        if (item.tag!='bitmap' or not name.startswith('b') or not name[1:].isdigit()
                or name!=f'b{int(name[1:])}' or item.get('filename')!=name+'.png'):
            raise ValueError('地图资源名称与文件不符')
        key=int(name[1:])
        if key in keys:
            raise ValueError(f'重复的图块 {name}')
        keys.add(key)
    outer={k for k in keys if k<cols*rows}
    expected={OFFSET+y*cols+x for y in range(city.rows) for x in range(city.cols)} if city else set()
    if len(outer)!=info['interior_tiles'] or keys-outer!=expected:
        raise ValueError('地图分块缺失或索引越界')
    generated=module(grid,cols,rows,side,keys,detail=city)
    if (folder/'generated/Beijing.mc').read_text()!=generated:
        raise ValueError('地图程序的坐标、图块或查找逻辑已改变，请重新制图')
    palette=[v for c in colors for v in getrgb(c)]
    signature=sha256(generated.encode())
    signature.update((dest/'bitmaps.xml').read_bytes())
    for key in sorted(keys):
        path=dest/f'b{key}.png'
        check_file(path,side,palette)
        signature.update(sha256(path.read_bytes()).digest())
    result=signature.hexdigest()
    if 'resource_sha256' in info and result!=info['resource_sha256']:
        raise ValueError('地图资源在生成后被改动，请重新制图')
    return result


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    print(check(parser.parse_args().folder))
