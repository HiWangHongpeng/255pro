"""用合成 FIT 的时间和位置独立对齐模拟器记录，核对心率及步频。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from tools.activity_fit import distance_m, inspect, read_activity, timed_records
from tools.heart_replay import pulse


def activity(path):
    _,messages,_,windows = read_activity(path)
    records = (m for m in messages if m.name=='record')
    return windows[0][0],list(timed_records(records,windows))


def validate_source(start,records):
    if len(records)!=401:
        raise ValueError('输入不是 401 点心率测试样本')
    for i,m in enumerate(records):
        if (m.timestamp!=start+1000*i or m.heart_rate!=pulse(i) or m.cadence!=80+(i//20)%10
                or m.position_lat is None or m.position_long is None):
            raise ValueError('心率测试样本缺失坐标或时间及传感器编码异常')


def metrics(pairs):
    stats = {'pairs':len(pairs)}
    for key in ('heart_rate','cadence'):
        differences = [abs(getattr(actual,key)-getattr(expected,key))
                       for actual,expected in pairs if (getattr(actual,key) or 0)>0]
        stats[key] = dict(compared=len(differences),missing=len(pairs)-len(differences),
                          exact=differences.count(0),max_error=max(differences,default=None),
                          mae=round(sum(differences)/len(differences),3) if differences else None)
    return stats


def align(source,start,records):
    # 仅比较计时窗口内的记录。按墙钟匹配时不删除暂停期间已播放的输入秒数。
    timed = []
    spatial = []
    offsets = Counter()
    for record in records:
        i = round((record.timestamp-start)/1000)
        if 0<=i<len(source):
            timed.append((record,source[i]))
        if record.position_lat is None or record.position_long is None:
            continue
        # 位置匹配独立于心率值。只接受前后 3 秒内唯一一个相距不超过 1 米的点。
        matches = [j for j in range(max(i-3,0),min(i+4,len(source)))
                   if distance_m((record.position_lat,record.position_long),
                                 (source[j].position_lat,source[j].position_long))<=1]
        if len(matches)==1:
            j = matches[0]
            spatial.append((record,source[j]))
            offsets[j-i]+=1
    return dict(records=len(records),by_time=metrics(timed),by_position=metrics(spatial),
                no_position_match=len(records)-len(spatial),offsets_s=dict(sorted(offsets.items())))


def compare(source_path,path,after=20):
    src_start,source = activity(source_path)
    validate_source(src_start,source)
    if source_path.read_bytes()==path.read_bytes():
        raise ValueError('不能将回放输入当作模拟器记录')
    start,records = activity(path)
    report = inspect(path,after=after)
    report['alignment'] = align(source,start,records)
    report['after']['alignment'] = align(source,start,[m for m in records if m.timestamp>=start+after*1000])
    report['source_sha256'] = hashlib.sha256(source_path.read_bytes()).hexdigest()
    report['activity_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('activity',type=Path)
    parser.add_argument('--after',type=int,default=20)
    args = parser.parse_args()
    result = compare(args.source,args.activity,args.after)
    print(json.dumps(result,indent=2))
    matched = result['alignment']['by_position']['heart_rate']
    if not matched['compared']:
        parser.exit(1,'没有可按位置核对的心率样本。\n')
