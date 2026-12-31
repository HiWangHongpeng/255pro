"""仅用于独立 SDK 镜像。配合 stop_display.py 的 prepare 步骤和定位对照。"""
import ctypes as c
from pathlib import Path
import subprocess
import sys
import time
import zlib

import stop_display as ui


def run(start, target, seconds, *, memory=False, frames=False, ahead=False, meter=False, laps=False, omit_lap=False, split=None):
    ui.display = c.c_void_p(ui.x.XOpenDisplay(b':1'))
    if not ui.display or target not in ('field', 'app') or start < time.monotonic():
        raise ValueError('需要独立 Xvfb、程序类型和将来时刻')
    ui.root = ui.x.XDefaultRootWindow(ui.display)
    folder = Path('/tmp/samples')
    folder.mkdir()
    # 对短时北京回放，可在采集结束后统一落盘，避免逐帧文件 I/O 改变采样节奏。
    pending = [] if '--defer-frames' in sys.argv and frames and seconds<=200 else None
    strips = bytearray()
    events = [(0, 'play', 632, 447)]
    if target == 'field':
        events += [(-.4, 'start', 660, 295), (seconds, 'stop', 660, 295),
                   (seconds+.4, 'save', 865, 297)]
    if split:
        if split not in ('near','far','middle','both') or target!='field' or laps or meter or ahead:
            raise ValueError('分圈试验参数不符')
        if split=='both':
            if seconds<=46:
                raise ValueError('两次分圈需要超过 46 秒')
            events.extend([(13,'lap',753,341),(46,'lap2',753,341)])
        else:
            events.append(({'near':13,'far':46,'middle':seconds/2}[split],'lap',753,341))
    if laps:
        from lap_clock import commands
        for at, key in commands():
            x, y = (753,341) if key.startswith('lap') else (752,296)
            events.append((at,key,x,y))
    if meter:
        events += [(115,'pause2',752,296),(125,'resume2',752,296)]
    if ahead or meter:
        if target == 'field':
            events += [(13,'lap',753,341),(26,'pause',752,296),(35,'resume',752,296)]
        else:
            events += [(11,'zoom2',25,313),(23,'zoom4',25,313),
                       (37,'eastMode',373,220),(38,'east',25,313),
                       (46,'northMode',373,220),(47,'south',50,401),(53,'back',373,400)]
    if omit_lap:
        if target!="field" or not ahead or meter or laps or split:
            raise ValueError("仅支持单次分圈与暂停的字段对照")
        events = [event for event in events if event[1]!="lap"]
    events += [(i/4+.125, 'sample', 0, 0) for i in range(4*seconds)]
    for at, name, a, b in sorted(events):
        time.sleep(max(0, start+at-time.monotonic()))
        if name != 'sample':
            ui.press(a, b)
            print(name, round(time.monotonic()*1000), flush=True)
        else:
            raw = ui.capture(80, 184, 260, 260)
            now = round(time.monotonic()*1000)
            if memory:
                strips.extend(ui.capture(190, 596, 190, 26))
            offset = 4*(130*260+130)
            print(name, now, int(raw[offset:offset+3]==bytes((0, 0, 255))), flush=True)
            if laps or frames:
                path=folder/f'{round((at-.125)*4)}.z'
                encoded=zlib.compress(raw,1)
                if pending is None:
                    path.write_bytes(encoded)
                else:
                    pending.append((path,encoded))
            elif at % 1 == .125:
                (folder/f'{int(at)}.z').write_bytes(zlib.compress(raw, 1))
    if pending:
        for path,encoded in pending:
            path.write_bytes(encoded)
    if strips:
        (folder/'memory.z').write_bytes(zlib.compress(strips))


if __name__ == '__main__':
    if sys.argv[1] == 'log':
        with subprocess.Popen(['monkeydo', '/tmp/f.prg', 'fr255'], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True) as program:
            for line in program.stdout:
                print(round(time.monotonic()*1000), line.strip(), flush=True)
    else:
        run(float(sys.argv[1]), sys.argv[2], int(sys.argv[3]), memory='--memory' in sys.argv[4:],
            ahead='--ahead' in sys.argv[4:], meter='--meter' in sys.argv[4:],
            omit_lap='--omit-lap' in sys.argv[4:],
            laps='--laps' in sys.argv[4:], frames='--frames' in sys.argv[4:],
            split=sys.argv[sys.argv.index('--split')+1] if '--split' in sys.argv[4:] else None)
