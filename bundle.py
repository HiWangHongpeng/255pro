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


def compile_programs(work,dest,target):
    compiler = shutil.which('monkeyc')
    env = os.environ.copy()
    if not compiler and Path('/workspace/ciq/bin/monkeyc').is_file():
        compiler = '/workspace/ciq/bin/monkeyc'
        env['JAVA_TOOL_OPTIONS'] = env.get('JAVA_TOOL_OPTIONS','')+' -Duser.home=/workspace/ciq-home'
    if not compiler:
        raise ValueError('未找到 monkeyc，请先安装 Connect IQ SDK 和 fr255 设备包，或只生成预览')
    if env.get('CIQ_KEY'):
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
        # 仅复制 PRG，编译器生成的调试文件留在临时目录。
        subprocess.run([compiler,'-f',name+'.jungle','-d','fr255','-y',str(key),
                        '-o','build/'+filename],cwd=work,env=env,check=True)
        out = dest/filename
        shutil.copyfile(work/'build'/filename,out)
        if not out.stat().st_size:
            raise ValueError('编译器生成了空程序')
        programs[filename] = dict(bytes=out.stat().st_size,sha256=digest(out))
    return programs


def capacity(programs,free_kib):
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
             f"已检查 {report['coverage']['probes']:,} 个位置，等高距 40 米，未发现 DEM 缺测。"]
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
    return '\n'.join(lines)


def publish(dest,report):
    instructions = summary(report)
    if report['programs']:
        instructions += '\n签名方式为' + ('临时开发签名。' if report['signature']=='temporary' else '本地开发签名。')
        instructions += '''

仅适用于普通版 Garmin Forerunner 255，开发测试用。请先在安全短途测试。
解压后仅复制所需 PRG 到手表 GARMIN/APPS 文件夹，安全弹出手表。
field.prg 为数据字段。打开原厂运动的数据页，添加 Connect IQ 的 FR255 Pro，建议整页单字段。
app.prg 为独立看图应用。需要原厂活动记录时使用数据字段。
同类程序使用相同应用标识。更换路线可能覆盖旧版本，请保留旧安装包。
无需修改固件。请核对地图与实际路线，勿将本程序作为唯一导航工具。

道路与山径 © OpenStreetMap contributors，ODbL，https://www.openstreetmap.org/copyright
高程来自 AWS Terrain Tiles Skadi，https://registry.opendata.aws/terrain-tiles/
本包包含路线位置。分享前请核对隐私和数据许可。
'''
    else:
        instructions += '\n道路与山径 © OpenStreetMap contributors，ODbL，https://www.openstreetmap.org/copyright\n高程来自 AWS Terrain Tiles Skadi。\n'
    (dest/'说明.txt').write_text(instructions,encoding='utf-8')
    (dest/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    if report['programs']:
        path = dest/'FR255-Pro.zip'
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as archive:
            for name in (*report['programs'],'report.json','说明.txt','preview.png'):
                archive.write(dest/name,name)
        verify_archive(path)


def verify_archive(path):
    """检查本工具生成的包和清单是否一致，不解压或安装。"""
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError('压缩包校验失败')
        report = json.loads(archive.read('report.json'))
        programs = report['programs']
        names = set(programs)
        expected = names | {'report.json','说明.txt','preview.png'}
        if (report['device']!='fr255' or not names or not names<={'field.prg','app.prg'}
                or set(archive.namelist())!=expected or len(archive.namelist())!=len(expected)):
            raise ValueError('机型或压缩包文件列表不符')
        for name,info in programs.items():
            data = archive.read(name)
            if not data or len(data)!=info['bytes'] or hashlib.sha256(data).hexdigest()!=info['sha256']:
                raise ValueError('归档程序校验失败')
        if capacity(programs,report['capacity']['free_kib'])!=report['capacity']:
            raise ValueError('容量清单不符')
        return report


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description='只读核对 FR255 Pro 安装包和可选的手表挂载盘剩余空间')
    parser.add_argument('archive',type=Path)
    parser.add_argument('--volume',type=Path,help='手表挂载盘的根目录')
    args = parser.parse_args()
    try:
        report = verify_archive(args.archive)
        print('文件列表、CRC、程序大小与 SHA-256 校验通过')
        if args.volume:
            if not (args.volume/'GARMIN'/'APPS').is_dir():
                raise ValueError('请提供包含 GARMIN/APPS 的挂载盘根目录')
            free = shutil.disk_usage(args.volume).free//1024
            current = capacity(report['programs'],free)
            print(f"当前挂载盘可用 {free:,} KiB，程序共需 {current['required_bytes']:,} 字节。请预留系统空间。")
    except (OSError,KeyError,TypeError,ValueError,zipfile.BadZipFile) as error:
        parser.exit(1,f'检查失败，{error}\n')
