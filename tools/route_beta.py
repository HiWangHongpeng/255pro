"""导出单个 fr255 数据字段 IQ。仅本地打包，不上传或安装。"""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import uuid
import xml.etree.ElementTree as ET

from bundle import PROJECT, digest

IQ='FR255-Pro-Route-Beta.iq'
PART='006-B3992-00'


def config():
    try:
        app_id=uuid.UUID(os.environ.get('CIQ_BETA_ID','')).hex
    except ValueError as exc:
        raise ValueError('请用 CIQ_BETA_ID 指定个人测试版的独立 UUID') from exc
    for name in ('field.xml','app.xml'):
        if app_id==ET.parse(PROJECT/name).find('{*}application').get('id'):
            raise ValueError('个人测试版需要独立于常规 PRG 的应用 ID')
    key=Path(os.environ.get('CIQ_KEY','')).expanduser().resolve()
    if not key.is_file() or key.is_relative_to(PROJECT):
        raise ValueError('请通过 CIQ_KEY 指定仓库外的开发签名文件')
    return app_id,key


def unpack(files,app_id):
    """检查 SDK 导出结构和目标。这里只检查签名材料存在，不代替 Garmin 验签。"""
    app=ET.fromstring(files['manifest.xml']).find('{*}application')
    if app is None or (app.get('type'),app.get('entry'),app.get('id'))!=('datafield','FieldApp',app_id):
        raise ValueError('IQ 字段应用标识或入口不符')
    products=app.findall('.//{*}product')
    if len(products)!=1 or products[0].get('partNumber')!=PART:
        raise ValueError('IQ 必须只包含普通版 fr255')
    product=products[0]
    filename=product.get('filename','')
    version=product.get('minFirmwareVersion','')
    if (not filename.startswith(PART+'/') or not filename.endswith('.prg') or not version.isdecimal()
            or not product.get('sig') or not files.get('manifest.sig2') or not files.get('dev_key.pub')
            or not files.get(filename) or [k for k in files if k.endswith('.prg')]!=[filename]):
        raise ValueError('IQ 产品信息、程序或签名材料不完整')
    return files[filename],dict(filename=IQ,part=PART,min_firmware=version,
                                signer_sha256=sha256(files['dev_key.pub']).hexdigest())


def export(work,dest,compiler,env):
    try:
        import libarchive
    except (ImportError,OSError) as exc:
        raise ValueError('导出 IQ 需要 libarchive 和 Python 包 libarchive-c') from exc
    app_id,key=config()
    manifest=ET.parse(work/'field.xml')
    ET.register_namespace('iq','http://www.garmin.com/xml/connectiq')
    manifest.find('{*}application').set('id',app_id)
    manifest.write(work/'field.xml',encoding='utf-8',xml_declaration=True)
    out=dest/IQ
    subprocess.run([compiler,'-f','field.jungle','-y',str(key),'-o',str(out.resolve()),'-e','-r','-w'],
                   cwd=work,env=env,check=True)
    files={}
    with libarchive.file_reader(str(out)) as archive:
        for item in archive:
            if item.pathname in files:
                raise ValueError('IQ 内有重复文件')
            files[item.pathname]=b''.join(item.get_blocks())
    program,info=unpack(files,app_id)
    (dest/'field.prg').write_bytes(program)
    info.update(bytes=out.stat().st_size,sha256=digest(out))
    return info
