"""复核原厂 FIT 的记录设备与活动时段。仅在内存中比较序列号和绝对时间。"""
import argparse
import json
from pathlib import Path
import re

from tools.activity_fit import read_activity


# Garmin FIT SDK 21.225.0，File.ACTIVITY、Manufacturer.GARMIN、GarminProduct.FR255。
ACTIVITY, GARMIN, FR255 = 4, 1, 3992


def firmware_issue(label, versions):
    """手表固件一般显示为整数部分加两位小数。允许表格省略末尾零。"""
    if len(versions)!=1:
        return None  # 缺失与冲突已在来源检查中报告
    match = re.fullmatch(r'[vV]?(\d{1,3})(?:\.(\d{1,2}))?',label.strip())
    if not match:
        return '无法核对表格固件，请填写手表显示的数字版本'
    version = int(match[1])*100+int((match[2] or '').ljust(2,'0'))
    if version!=round(versions[0]*100):
        return 'FIT 记录设备软件版本与表格固件不一致，请核实'


def has_counter(messages):
    """仅查实验计数器的名称。模拟器的应用 ID 可能全零，不能用来证明设备身份。"""
    return any(m.name=='field_description' and m.field_name in ('fr255_fixes','fr255_total')
               for m in messages)


def developer_summary(messages):
    """只报告附加字段的数量。消息带有开发者字段时，缺值也计入。"""
    counts = dict(descriptions=0,record=0,record_with_value=0,lap=0,session=0,max_per_record=0)
    for m in messages:
        if m.name=='field_description':
            counts['descriptions'] += 1
        elif m.name in ('record','lap','session'):
            n = m.developer_count if hasattr(m,'developer_count') else len(m.developer_fields)
            if n:
                counts[m.name] += 1
                if m.name=='record':
                    populated = (m.developer_value if hasattr(m,'developer_value')
                                 else any(f.has_value() for f in m.developer_fields))
                    counts['record_with_value'] += int(populated)
                    counts['max_per_record'] = max(counts['max_per_record'],n)
    return counts


class SourceBatch:
    """按表格顺序处理同一块表的活动，返回可公开的非标识字段。"""
    def __init__(self):
        self._serial = None
        self._version = None
        self._periods = []
        self._previous_start = None

    def add(self, messages, windows):
        files = [m for m in messages if m.name=='file_id']
        # 设备索引 0 表示记录设备。外接传感器不可作为手表证据。
        creators = [m for m in messages if m.name=='device_info' and m.device_index==0]
        sources = files+creators
        products = sorted({m.product for m in sources if m.product is not None})
        versions = sorted({m.software_version for m in creators if m.software_version})
        serials = {m.serial_number for m in sources if m.serial_number not in (0,None,0xffffffff)}
        issues = []
        if has_counter(messages):
            issues.append('发现定位回调实验计数器同名字段，可能影响 FIT 记录频率，请单独复核，勿用作普通版验收')
        if len(files)!=1 or files[0].type!=ACTIVITY:
            issues.append('缺少唯一的 FIT 活动文件标识')
        if not creators:
            issues.append('缺少记录设备信息，无法核对手表来源')
        if not sources or any(m.manufacturer!=GARMIN or m.product!=FR255 for m in sources):
            issues.append('文件或记录设备未一致标明 Garmin 普通版 FR255')
        if not serials:
            issues.append('缺少有效设备序列号，无法确认同一块手表')
        elif len(serials)>1:
            issues.append('文件与记录设备的序列号存在冲突')
        else:
            serial = next(iter(serials))
            if self._serial is None:
                self._serial = serial
            elif self._serial!=serial:
                issues.append('记录设备序列号与本批首次有效值不同')
        if len(versions)!=1:
            issues.append('记录设备软件版本缺失或存在冲突')
        elif self._version is None:
            self._version = versions[0]
        elif self._version!=versions[0]:
            issues.append('记录设备软件版本与本批首次有效值不同')

        start,end = windows[0][0],windows[-1][1]
        if self._previous_start is not None and start<self._previous_start:
            issues.append('活动开始时间与输入顺序不符')
        if any(start<b and a<end for a,b in self._periods):
            issues.append('活动时间与前面记录重叠，请排查重复导出或设备时钟')
        self._periods.append((start,end))
        self._previous_start = start
        result = dict(product_ids=products,creator_messages=len(creators),software_versions=versions,
                      has_serial=bool(serials),issues=issues)
        fields = developer_summary(messages)
        if any(fields.values()):
            result['developer'] = fields
        return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',type=Path,nargs='+',help='按开始时间排列的原厂活动文件')
    args = parser.parse_args()
    batch = SourceBatch()
    rows = []
    for i,path in enumerate(args.activities,1):
        _,messages,_,windows = read_activity(path,compact=True)
        rows.append(dict(index=i,**batch.add(messages,windows)))
        del messages
    print(json.dumps(rows,indent=2,ensure_ascii=False))
    if any(row['issues'] for row in rows):
        parser.exit(1,'有待复核的活动来源，详见 issues。\n')
