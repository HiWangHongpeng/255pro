"""为模拟器创建等间隔时间轴，不修改原始 GPX。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

folder = Path(sys.argv[1] if len(sys.argv)>1 else "build/real")
tree = ET.parse(folder / "route.gpx")
ET.register_namespace("", tree.getroot().tag[1:].split("}")[0])
start = datetime(2025, 1, 1, tzinfo=timezone.utc)
for i, stamp in enumerate(tree.findall(".//{*}trkpt/{*}time")):
    stamp.text = (start + timedelta(seconds=i)).isoformat().replace("+00:00", "Z")
for path in ("{*}time", "{*}metadata/{*}time"):
    stamp = tree.find(path)
    if stamp is not None:
        stamp.text = "2025-01-01T00:00:00Z"
tree.write(folder / "play.gpx", encoding="utf-8", xml_declaration=True)
