"""仅在固定 SDK 镜像内的独立 Xvfb 桌面运行。启动回放并抓取状态栏，不修改字段。"""
import ctypes as c
import json
from pathlib import Path
import sys
import time
import zlib


class XImage(c.Structure):
    _fields_ = [('width', c.c_int), ('height', c.c_int), ('offset', c.c_int),
                ('format', c.c_int), ('data', c.c_void_p), ('order', c.c_int),
                ('unit', c.c_int), ('bit_order', c.c_int), ('pad', c.c_int),
                ('depth', c.c_int), ('stride', c.c_int), ('bpp', c.c_int)]


x = c.CDLL('libX11.so.6')
xt = c.CDLL('libXtst.so.6')
x.XOpenDisplay.restype = c.c_void_p
x.XGetImage.restype = c.POINTER(XImage)


def capture(left, top, width, height):
    img = x.XGetImage(display, root, left, top, width, height, 0xffffff, 2)
    if not img:
        raise RuntimeError('无法读取模拟器窗口')
    try:
        if img.contents.bpp != 32 or img.contents.stride != 4*width or img.contents.order != 0:
            raise RuntimeError('需要小端 Xvfb 32 位像素')
        return c.string_at(img.contents.data, width*height*4)
    finally:
        x.XDestroyImage(img)


def press(a, b):
    xt.XTestFakeMotionEvent(display, 0, a, b, 0)
    for value in (1, 0):
        xt.XTestFakeButtonEvent(display, 1, value, 0)
    x.XSync(display, False)


def move_activity_window():
    """固定镜像无窗口标题，确认 Activity Data 出现后才移动它。"""
    children = c.POINTER(c.c_ulong)()
    count = c.c_uint()
    x.XQueryTree(display, root, c.byref(c.c_ulong()), c.byref(c.c_ulong()),
                 c.byref(children), c.byref(count))
    found = False
    for i in range(count.value):
        # 在此镜像中弹窗没有 X11 标题，使用已验证的窗口尺寸。
        geom = [c.c_int() for _ in range(7)]
        x.XGetGeometry(display, children[i], *(c.byref(v) for v in geom))
        if (geom[3].value, geom[4].value) == (489, 393):
            x.XMoveWindow(display, children[i], 600, 113)
            x.XSync(display, False)
            found = True
    if children:
        x.XFree(children)
    return found


def selected():
    # 固定镜像中 FIT/GPX Playable File 字样比默认数据源长。禁用的下拉框文字为浅灰。
    # 仅看下限会把整个窗口消失后的黑屏当成文字。
    return 260 < sum(g<128 for g in capture(905,132,145,21)[1::4]) < 145*21//2


def ready(control=False):
    # 固定香港地图普通字段在计时前显示黄色 READY，避免只加载了活动面板。
    if control:
        # 纯计时字段起播前显示白色 CONTROL 0s。
        title = capture(140,314,140,27)
        visible = 600 < sum(title[i:i+3]==b'\xff\xff\xff' for i in range(0,len(title),4)) < 1500
    else:
        title = capture(180,212,57,21)
        visible = sum(title[i:i+3]==bytes((0,170,255)) for i in range(0,len(title),4))>=150
    return (selected() and 50 < sum(g<128 for g in capture(867,480,96,20)[1::4]) < 96*20//2
            and visible)


def prepare(fit=False,checked=False,control=False):
    # Xvfb、菜单和 SDK 在冷启动时可能尚未响应。只在播放前重试，
    # 不改变操作或采样时钟，也不在计时中重放任何按键。
    for attempt in range(4):
        if attempt:
            esc = x.XKeysymToKeycode(display, x.XStringToKeysym(b'Escape'))
            for down in (1,0):
                xt.XTestFakeKeyEvent(display,esc,down,0)
            x.XSync(display,False)
            time.sleep(.5)
        press(146,11)
        time.sleep(.6)
        press(179,61)
        for _ in range(12):
            time.sleep(.25)
            if move_activity_window():
                break
        else:
            continue
        break
    else:
        raise RuntimeError('找不到 Activity Data 窗口')
    time.sleep(.5)
    if checked:
        for _ in range(4):
            # 大地图首次启动可能再次移动窗口，重试前恢复固定位置。
            if not move_activity_window():
                time.sleep(.5)
                continue
            time.sleep(.2)
            if selected():
                break
            press(1058,141)
            time.sleep(.9)
            press(964,87)
            time.sleep(.9)
        if not selected():
            raise RuntimeError('未切换到可播放文件数据源，停止采集')
        press(916,193)
        time.sleep(1)
    else:
        for a, b in [(1058, 141), (964, 87), (916, 193)]:
            press(a, b)
            time.sleep(.3)
    suffix = b'f i t' if fit else b'g p x'
    for key in (b'slash t m p slash a period '+suffix+b' Return').split():
        code = x.XKeysymToKeycode(display, x.XStringToKeysym(key))
        for value in (1, 0):
            xt.XTestFakeKeyEvent(display, code, value, 0)
        x.XFlush(display)
        time.sleep(.25)
    time.sleep(1)
    if checked:
        # 加载后进度条下方应有「当前 / 总时长」，排除选择框未退出或仍只有当前时刻。
        for _ in range(32):
            if ready(control):
                break
            time.sleep(.25)
        else:
            raise RuntimeError('未同时显示待机字段和文件播放时长，停止采集')
    Path('/tmp/ready.z').write_bytes(zlib.compress(capture(0, 0, 1100, 630), 1))


if __name__ == '__main__':
    display = c.c_void_p(x.XOpenDisplay(b':1'))
    if not display:
        sys.exit('请检查测试环境和停止时间')
    root = x.XDefaultRootWindow(display)
    if sys.argv[1] == 'prepare':
        prepare(fit='--fit' in sys.argv,checked='--checked' in sys.argv,control='--control' in sys.argv)
        sys.exit()
    start, stop = float(sys.argv[1]), int(sys.argv[2])
    if stop not in (55, 59, 75):
        sys.exit('停止时间应为 55、59 或 75 秒')
    out = Path('/tmp/samples')
    out.mkdir()
    steps = [(0, 'start', 660, 295), (.25, 'play', 632, 447), (26, 'lap', 753, 341),
             (34, 'pause', 752, 296), (43, 'resume', 752, 296),
             (stop, 'stop', 660, 295), (stop+.35, 'save', 865, 297)]
    # 每秒四次，错开按键时间。整幅画面仅在关键时刻保存。
    steps += [(i/4+.125, 'sample', 0, 0) for i in range(stop*4)]
    stamps, commands, strips = [], {}, bytearray()
    for at, name, a, b in sorted(steps):
        time.sleep(max(0, start+at-time.monotonic()))
        if name != 'sample':
            press(a, b)
            commands[name] = round((time.monotonic()-start)*1000)
        else:
            strips.extend(capture(190, 596, 190, 26))
            stamps.append(round((time.monotonic()-start)*1000))
            if at in (16.625, 38.625, 54.625, 58.625, 60.625, 67.625, 74.625):
                (out/('%d.z' % at)).write_bytes(zlib.compress(capture(0, 0, 1100, 630), 1))
    (out/'stamps.json').write_text(json.dumps(stamps))
    (out/'memory.z').write_bytes(zlib.compress(strips))
    print(json.dumps(commands))
