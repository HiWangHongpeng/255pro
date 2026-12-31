"""将已检查的地图编译成 fr255 安装包，隔离每次的生成文件。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile


PROJECT = Path(__file__).resolve().parent
TARGETS = {'field':('field',),'app':('app',),'both':('field','app')}


def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()


def compile_programs(work,dest,target,*,beta=None,combined=False):
    compiler = shutil.which('monkeyc')
    env = os.environ.copy()
    if not compiler and Path('/workspace/ciq/bin/monkeyc').is_file():
        compiler = '/workspace/ciq/bin/monkeyc'
        env['JAVA_TOOL_OPTIONS'] = env.get('JAVA_TOOL_OPTIONS','')+' -Duser.home=/workspace/ciq-home'
    if not compiler:
        raise ValueError('未找到 monkeyc，请先安装 Connect IQ SDK 和 fr255 设备包，或只生成预览')
    if beta is not None:
        if target!='field':
            raise ValueError('IQ 导出仅支持数据字段')
        from tools.route_beta import config,export
        config()
    elif env.get('CIQ_KEY'):
        key = Path(env['CIQ_KEY']).resolve()
        if not key.is_file():
            raise ValueError('CIQ_KEY 未指向有效的开发签名文件')
    else:
        key = work/'temporary.der'
        pem = subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:4096'],
                             check=True,capture_output=True).stdout
        subprocess.run(['openssl','pkcs8','-topk8','-nocrypt','-outform','DER','-out',str(key)],
                       input=pem,check=True)
    for name in ('source','resources',*TARGETS[target]):
        if work.resolve().is_relative_to(PROJECT/name):
            raise ValueError('请将结果保存在程序源码目录之外')
        shutil.copytree(PROJECT/name,work/name)
    programs = {}
    for name in TARGETS[target]:
        for suffix in ('.jungle','.xml'):
            shutil.copyfile(PROJECT/(name+suffix),work/(name+suffix))
        filename = name+'.prg'
        out = dest/filename
        if beta is not None:
            if combined:
                from tools.combined_build import configure
                configure(work,env)
            beta.update(export(work,dest,compiler,env))
        else:
            # 仅复制 PRG，编译器生成的调试文件留在临时目录。
            subprocess.run([compiler,'-f',name+'.jungle','-d','fr255','-y',str(key),
                            '-o','build/'+filename],cwd=work,env=env,check=True)
            shutil.copyfile(work/'build'/filename,out)
        if not out.stat().st_size:
            raise ValueError('编译器生成了空程序')
        programs[filename] = dict(bytes=out.stat().st_size,sha256=digest(out))
    return programs


def capacity(programs,free_kib):
    if free_kib is not None and (type(free_kib) is not int or free_kib<0):
        raise ValueError('可用空间应为非负整数 KiB')
    needed = sum(item['bytes'] for item in programs.values())
    if free_kib is not None and needed>free_kib*1024:
        raise ValueError(f'手表空间不足，需 {needed:,} 字节，输入可用量为 {free_kib:,} KiB')
    return dict(required_bytes=needed,free_kib=free_kib,checked=free_kib is not None)


def summary(report):
    layers = report['layers']
    height = report['elevation']
    up = '低起伏，累计值不可靠' if height['low_relief'] else f"预计爬升 {height['ascent_m']:,} 米"
    lines = ['FR255 Pro  ·  离线地形图',
             f"{report['distance_m']/1000:.2f} 公里  ·  两侧各 {report['corridor_m']} 米",
             f"{report['tiles']} 个分块  ·  {len(height['climbs'])} 段爬坡  ·  {up}",
             f"已检查 {report['coverage']['probes']:,} 个位置，等高距 {report.get('interval_m',40)} 米，未发现 DEM 缺测。"]
    if 'basemap' in report:
        lines.append(f"北京四米底图 {report['basemap']['tiles']} 块，青线为规划路线，浅蓝点为最近轨迹。BJ MAP 时自由看图，首次匹配路线后开启偏航提醒。预览与路口统计仅对应路线走廊。")
    junctions = report['coverage'].get('junctions')
    if junctions:
        lines.append(f"已核对 {junctions['interior']:,} 个路口附近的 {junctions['first_segments']:,} 段道路和山径。")
        merged = junctions['eligible']-junctions['joined']
        if merged:
            lines.append(f"有 {merged} 个路口在分块取整后不足三个相邻端点，请结合现场路标判断。")
    nav = report.get('navigation')
    if nav and nav['retained_points']<report['points']:
        lines.append(f"导航索引从 {report['points']:,} 点压缩至 {nav['retained_points']:,} 点，已按原始里程逐点核对。")
    profile = report.get('gpx_profile')
    if profile and profile['status']=='different':
        places = '、'.join(f'{pct}%' for pct in profile['outside_percent'])
        lines.append(f'路线进度 {places} 处的剩余爬升与 GPX 自带高程差异较大，请复核。')
    elif profile and profile['status']!='within':
        lines.append('GPX 自带海拔不完整、异常或恒定，无法交叉核对剩余爬升。')
    if 'contour_labels' in report:
        lines.append(f"已放置 {report['contour_labels']} 处高程标注，手表按可用空间显示。")
    for key,label in [('contour','等高线'),('road','道路'),('trail','山径')]:
        if not layers[key]:
            lines.append('提示：本走廊内没有'+label+'线段。')
    for name,data in report['programs'].items():
        lines.append(f"{name}    {data['bytes']:,} 字节")
    if report['programs']:
        cap = report['capacity']
        status = f"输入可用量 {cap['free_kib']:,} KiB，文件大小检查通过" if cap['checked'] else '未提供手表可用空间，未核对容量'
        lines.append(f"共需 {cap['required_bytes']:,} 字节。{status}。")
        lines.append('计算仅含 PRG 文件，安装时还需留出系统空间。')
    else:
        lines.append('仅预览，未编译安装包。')
    if 'beta' in report:
        lines.append(f"个人测试包 {report['beta']['filename']} 已在本机生成，尚未上传。只在 Garmin 开发者上传页勾选 Beta App 后提交 IQ，同账号手机同步。")
    return '\n'.join(lines)


def publish(dest,report):
    instructions = summary(report)
    if report['programs']:
        instructions += '\n签名方式为' + ('临时开发签名。' if report['signature']=='temporary' else '本地开发签名。')
        instructions += '''

仅适用于普通版 Garmin Forerunner 255，开发测试用。请先在安全短途测试。
有数据线时，解压后仅复制所需 PRG 到手表 GARMIN/APPS 文件夹，安全弹出手表。
field.prg 为数据字段。打开原厂运动的数据页，添加 Connect IQ 的 FR255 Pro，建议整页单字段。
字段显示 READY 时尚未开始计时。运动中确认偏航时尝试短振动一次，关闭振动或开启勿扰时仅显示文字。请在安全场地核对真机提醒。
整页字段暂停时若仍能看到地图，RAM 是字段载入或重置后采样的最高已用字节数，N 是采样次数。采样可能漏掉瞬时峰值。
app.prg 为独立看图应用。需要原厂活动记录时使用数据字段。
青线上的黄色箭头沿 GPX 前进方向绘制，地图上北下南。箭头不表示手腕朝向，也不保证道路可通行。
最后一公里的沿线剩余距离向上取整到十米。黑白旗杆下端标出 GPX 终点。NEAR END 表示已接近，END ? 表示定位与末点有偏差。结束和保存仍需在原厂运动中操作。
独立应用按 START 切换缩放、东西和南北，UP/DOWN 调整。平移后地图固定，按 BACK 保持倍率并恢复跟随。
同类程序使用相同应用标识。更换路线可能覆盖旧版本，请保留旧安装包。
无需修改固件。请核对地图与实际路线，勿将本程序作为唯一导航工具。

道路与山径 © OpenStreetMap contributors，ODbL，https://www.openstreetmap.org/copyright
高程来自 AWS Terrain Tiles Skadi，https://registry.opendata.aws/terrain-tiles/
本包包含路线位置。分享前请核对隐私和数据许可。
'''
    else:
        instructions += '\n道路与山径 © OpenStreetMap contributors，ODbL，https://www.openstreetmap.org/copyright\n高程来自 AWS Terrain Tiles Skadi。\n'
    (dest/'说明.txt').write_text(instructions,encoding='utf-8')
    if report['programs']:
        report['format_version'] = 2
        report['attachments'] = {name:digest(dest/name) for name in ('说明.txt','preview.png')}
    (dest/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    if report['programs']:
        path = dest/'FR255-Pro.zip'
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as archive:
            if 'beta' in report:
                archive.write(dest/report['beta']['filename'],report['beta']['filename'])
            for name in (*report['programs'],'report.json','说明.txt','preview.png'):
                archive.write(dest/name,name)
        verify_archive(path)


def verify_map(report):
    if 'navigation' in report:
        nav = report['navigation']
        if (not isinstance(nav,dict)
                or not all(type(nav[k]) is int for k in ('retained_points','checked_points','pages','max_page_segments'))
                or not 2<=nav['retained_points']<=nav['checked_points']==report['points']
                or not 0<nav['pages']<=2000 or not 0<nav['max_page_segments']<=128
                or not 0<=nav['max_error_m']<=1):
            raise ValueError('导航页核对报告不一致')
    coverage = report['coverage']
    layers = report['layers']
    if (set(layers)!={'contour','road','trail','route'}
            or any(type(v) is not int or v<0 for v in layers.values())
            or not layers['route'] or sum(layers.values())!=report['segments']
            or report['segments']!=coverage['verified_segments']
            or not 0<report['tiles']==coverage['verified_tiles']<=2000
            or not 0<report['max_segments_per_tile']<=400
            or not 0<=report['contour_labels']<=report['tiles']
            or report['scale_m']!=4 or type(report['interval_m']) is not int or report['interval_m'] not in (20,40)
            or not 0<report['corridor_m']<=2000 or report['dem_missing']!=0
            or report['points']<2 or not 0<report['distance_m']<float('inf')
            or any(coverage[k]<=0 for k in ('probes','route_vertices','route_pixels'))):
        raise ValueError('图层、覆盖范围或分块清单不一致')
    if 'basemap' in report:
        base=report['basemap']
        if (not isinstance(base,dict) or base.get('mpp')!=4 or base.get('interval_m')!=report['interval_m']
                or base.get('overlay_segments')!=layers['route'] or 'beta' not in report
                or type(base.get('tiles')) is not int or not 1<=base['tiles']<=2046
                or not isinstance(base.get('resource_sha256'),str)
                or len(base['resource_sha256'])!=64
                or set(base['resource_sha256'])-set('0123456789abcdef')
                or not {'beijing.osm.pbf','beijing.poly'}<=report['inputs'].keys()):
            raise ValueError('北京底图与路线叠加报告不一致')
    if 'junctions' in coverage:
        j = coverage['junctions']
        if (not isinstance(j,dict) or any(type(j.get(k)) is not int for k in
                ('interior','eligible','joined','first_segments','missing_segments'))
                or not 0<=j['joined']<=j['eligible']<=j['interior']
                or j['missing_segments']!=0 or not 0<=j['first_segments']<=layers['road']+layers['trail']):
            raise ValueError('岔路核查报告不一致')


def verify_copy(report,program):
    """安全弹出前，只读比对用户指定的单个程序，允许手表端重命名。"""
    if program.suffix.lower()!='.prg':
        raise ValueError('请指定已复制的 PRG 文件')
    checksum = digest(program)
    for name,info in report['programs'].items():
        if checksum==info['sha256'] and program.stat().st_size==info['bytes']:
            if program.name.lower() in ('field.prg','app.prg') and program.name.lower()!=name:
                raise ValueError('文件名与实际程序类型不一致，原厂活动请使用 field.prg')
            return name
    raise ValueError('复制的程序与此安装包中的任何 PRG 都不一致')


def verify_archive(path,gpx=None):
    """检查本工具生成的包和清单是否一致，不解压或安装。"""
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError('压缩包校验失败')
        report = json.loads(archive.read('report.json'))
        if gpx is not None and digest(gpx)!=report['gpx']:
            raise ValueError('GPX 与打包输入不一致，请核对路线及文件版本')
        programs = report['programs']
        names = set(programs)
        expected = names | {'report.json','说明.txt','preview.png'}
        if 'beta' in report:
            from tools.route_beta import IQ, PART
            info=report['beta']
            if (names!={'field.prg'} or info['filename']!=IQ or info['part']!=PART or
                    IQ not in archive.namelist() or archive.getinfo(IQ).file_size!=info['bytes']
                    or hashlib.sha256(archive.read(IQ)).hexdigest()!=info['sha256']):
                raise ValueError('个人测试 IQ 与安装包记录不一致')
            expected.add(IQ)
        if (report['device']!='fr255' or not names or not names<={'field.prg','app.prg'}
                or set(archive.namelist())!=expected or len(archive.namelist())!=len(expected)):
            raise ValueError('机型或压缩包文件列表不符')
        for name,info in programs.items():
            data = archive.read(name)
            if not data or len(data)!=info['bytes'] or hashlib.sha256(data).hexdigest()!=info['sha256']:
                raise ValueError('归档程序校验失败')
        if capacity(programs,report['capacity']['free_kib'])!=report['capacity']:
            raise ValueError('容量清单不符')
        if ('format_version' in report or 'attachments' in report
                or 'verified_tiles' in report.get('coverage',{})):
            if report.get('format_version')!=2:
                raise ValueError('未知或不完整的安装包版本')
            verify_map(report)
            expected_hashes = {name:hashlib.sha256(archive.read(name)).hexdigest()
                               for name in ('说明.txt','preview.png')}
            if report.get('attachments')!=expected_hashes:
                raise ValueError('预览图或安装说明与清单不一致')
            text = archive.read('说明.txt').decode('utf-8').replace('\r\n','\n')
            if not text.startswith(summary(report)+'\n'):
                raise ValueError('安装说明与路线或容量报告不一致')
        return report


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description='只读核对 FR255 Pro 安装包和可选的手表挂载盘剩余空间')
    parser.add_argument('archive',type=Path)
    parser.add_argument('--volume',type=Path,help='手表挂载盘的根目录')
    parser.add_argument('--gpx',type=Path,help='核对生成此包时的原始 GPX 文件')
    parser.add_argument('--copy',type=Path,help='只读比对复制后的单个 PRG 文件')
    args = parser.parse_args()
    try:
        report = verify_archive(args.archive,args.gpx)
        print('文件列表、CRC、程序大小与 SHA-256 校验通过')
        if report.get('format_version')==2:
            print(f"已核对 {report['tiles']} 块的制图报告、预览图和说明文件")
        else:
            print('旧包未提供逐块重绘和附件摘要，仅执行基础包校验')
        if args.gpx:
            print('原始 GPX 与打包输入一致')
        if args.copy:
            name = verify_copy(report,args.copy)
            print(f'复制文件与包内 {name} 字节一致')
            if name=='app.prg':
                print('当前为独立应用。保留原厂运动记录请使用 field.prg。')
        if args.volume:
            if not (args.volume/'GARMIN'/'APPS').is_dir():
                raise ValueError('请提供包含 GARMIN/APPS 的挂载盘根目录')
            free = shutil.disk_usage(args.volume).free//1024
            current = capacity(report['programs'],free)
            print(f"当前挂载盘可用 {free:,} KiB，程序共需 {current['required_bytes']:,} 字节。请预留系统空间。")
    except (OSError,KeyError,TypeError,ValueError,zipfile.BadZipFile) as error:
        parser.exit(1,f'检查失败，{error}\n')
