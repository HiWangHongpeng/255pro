"""为模拟器创建等间隔时间轴，不修改原始 GPX。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

folder = Path(sys.argv[1] if len(sys.argv)>1 else "build/real")
tree = ET.parse(folder / "route.gpx")
namespace, _, _ = tree.getroot().tag.rpartition("}")
if namespace:
    ET.register_namespace("", namespace[1:])
start = datetime(2025, 1, 1, tzinfo=timezone.utc)
for i, point in enumerate(tree.findall(".//{*}trkpt")):
    stamp = point.find("{*}time")
    if stamp is None:
        stamp = ET.Element(point.tag[:-5]+"time")
        point.insert(1 if point.find("{*}ele") is not None else 0, stamp)
    stamp.text = (start + timedelta(seconds=i)).isoformat().replace("+00:00", "Z")
for path in ("{*}time", "{*}metadata/{*}time"):
    stamp = tree.find(path)
    if stamp is not None:
        stamp.text = "2025-01-01T00:00:00Z"
tree.write(folder / "play.gpx", encoding="utf-8", xml_declaration=True)
