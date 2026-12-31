"""SDK 专用。按 20 Hz 采样，保留相同画面的全部时间，每 5 帧同步读内存。"""
import ctypes as c
import json
from pathlib import Path
import sys
import time
import zlib

import stop_display as ui


def collect(start):
    ui.display=c.c_void_p(ui.x.XOpenDisplay(b':1'))
    if not ui.display or time.monotonic()>=start-.4:
        raise ValueError('起播时间或模拟器显示环境不符')
    ui.root=ui.x.XDefaultRootWindow(ui.display)
    folder=Path('/tmp/samples')
    folder.mkdir()
    data=[]
    shots=[]
    memory=bytearray()
    previous=None
    events=[(-400,'start',660,295),(0,'play',632,447),(100000,'lap',753,341),
            (200000,'stop',660,295),(200400,'save',865,297)]
    events.extend((50*i+25,'sample',i,0) for i in range(4000))
    for ms,action,x,y in sorted(events):
        time.sleep(max(0,start+ms*.001-time.monotonic()))
        if action!='sample':
            ui.press(x,y)
            print(action,round(time.monotonic()*1000),flush=True)
            continue
        before=round(time.monotonic()*1000)
        raw=ui.capture(80,184,260,260)
        after=round(time.monotonic()*1000)
        if x%5==2:
            memory.extend(ui.capture(190,596,190,26))
            print(action,after,flush=True)
        if previous!=raw:
            shots.append(zlib.compress(raw,1))
            previous=raw
        data.append([before,after,len(shots)-1])
    (folder/'times.json').write_text(json.dumps(data)+'\n')
    (folder/'memory.z').write_bytes(zlib.compress(memory))
    for i,raw in enumerate(shots):
        (folder/f'{i}.z').write_bytes(raw)


if __name__=='__main__':
    collect(float(sys.argv[1]))
