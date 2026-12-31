"""用 Garmin 官方 FIT SDK 和 fit-tool 独立检查单次活动，不输出坐标与传感器原值。"""
import argparse
import hashlib
import json
from pathlib import Path

from tools.activity_fit import read_activity


def check(path):
    from garmin_fit_sdk import Decoder, Stream
    data = path.read_bytes()
    # 完整性检查会移动读取位置，正式解码时使用独立的流。
    if not Decoder(Stream.from_byte_array(bytearray(data))).check_integrity():
        raise ValueError('Garmin FIT SDK 完整性检查未通过')
    decoded,errors = Decoder(Stream.from_byte_array(bytearray(data))).read()
    if errors:
        raise ValueError(f'Garmin FIT SDK 报告 {len(errors)} 个解码错误')
    _,messages,_,_ = read_activity(path)
    records = [m for m in messages if m.name=='record']
    raw = decoded.get('record_mesgs',[])
    lap_count = len(decoded.get('lap_mesgs',[]))
    if not raw or len(records)!=len(raw) or lap_count!=sum(m.name=='lap' for m in messages):
        raise ValueError('两套解码器记录数、圈数不一致或无记录')
    result = dict(sha256=hashlib.sha256(data).hexdigest(),records=len(raw),laps=lap_count)
    for name in ('heart_rate','cadence'):
        values = [m.get(name) for m in raw]
        if values!=[getattr(m,name) for m in records]:
            raise ValueError('两套解码器数值不一致 '+name)
        result[name] = dict(present=sum(v is not None for v in values),
                            positive=sum((v or 0)>0 for v in values))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',type=Path,nargs='+')
    args = parser.parse_args()
    print(json.dumps([check(p) for p in args.activities],indent=2))
