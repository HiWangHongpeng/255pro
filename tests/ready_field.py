"""在隔离的模拟器里等待地图字段稳定显示 READY。"""
import sys,time
sys.path.insert(0,'/tmp')
import stop_display as ui
ui.display=ui.c.c_void_p(ui.x.XOpenDisplay(b':1'))
ui.root=ui.x.XDefaultRootWindow(ui.display)
stable=0
for _ in range(150):
    title=ui.capture(180,212,57,21)
    yellow=sum(title[i:i+3]==bytes((0,170,255)) for i in range(0,len(title),4))
    stable=stable+1 if yellow>=150 else 0
    if stable>=3:
        break
    time.sleep(1)
else:
    raise SystemExit('未检测到稳定的 READY 标题')
