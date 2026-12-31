"""FR255 Pro 本地桌面地图工具。"""
import json
import os
from pathlib import Path
from queue import Queue, Empty
import subprocess
import sys
from threading import Thread
import tkinter as tk
from tkinter import ttk, filedialog, font

from PIL import Image, ImageTk
from bundle import summary
from prepare import prepare

INK = '#162f35'
GREEN = '#086553'
PAPER = '#f1f5f4'
CJK_FONTS = ('Noto Sans CJK SC','Microsoft YaHei UI','PingFang SC','WenQuanYi Micro Hei')
CHOICES = {'数据字段 · 原厂运动记录':'field', '个人 Beta · 数据字段 IQ':'beta', '北京四米底图 + GPX · Beta':'combined', '独立看图应用':'app', '两个程序':'both', '只生成预览':'preview'}


class Manager:
    def __init__(self,root):
        self.root = root
        self.busy = False
        self.events = Queue()
        root.title('FR255 Pro  |  离线地图')
        root.configure(bg=PAPER)
        root.protocol('WM_DELETE_WINDOW',self.close)
        families = set(font.families(root))
        face = next((f for f in CJK_FONTS
                     if f in families),font.nametofont('TkDefaultFont').actual('family'))
        for name in ('TkDefaultFont','TkTextFont','TkMenuFont'):
            font.nametofont(name).configure(family=face,size=10)
        self.face = face
        root.option_add('*Font','TkDefaultFont')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TEntry',padding=6)
        style.configure('TCombobox',padding=6)
        style.configure('TButton',padding=7)
        style.configure('Go.TButton',foreground='white',background=GREEN,padding=11)
        style.map('Go.TButton',background=[('disabled','#78928b'),('active','#074f43')])
        banner = tk.Frame(root,bg=INK,padx=26,pady=17)
        banner.pack(fill='x')
        tk.Label(banner,text='FR255 PRO   /   离线地图',fg='white',bg=INK,font=(self.face,16,'bold')).pack(side='left')
        tk.Label(banner,text='FORERUNNER 255    ·    260 × 260',fg='#88dfc1',bg=INK).pack(side='right')
        body = tk.Frame(root,bg=PAPER,padx=20,pady=18)
        body.pack(fill='both',expand=True)
        form = tk.Frame(body,bg='white',padx=21,pady=15)
        form.pack(side='left',fill='both')
        view = tk.Frame(body,bg='white',padx=16,pady=16)
        view.pack(side='right',padx=(15,0),fill='both',expand=True)
        self.gpx = tk.StringVar()
        self.output = tk.StringVar(value=str(Path('build/routes').resolve()))
        self.width = tk.StringVar(value='250')
        self.free = tk.StringVar()
        self.choice = tk.StringVar(value=next(iter(CHOICES)))
        self.offline = tk.BooleanVar()
        self.fine = tk.BooleanVar()
        self.beijing = tk.BooleanVar()
        self.route_labels = tk.BooleanVar()
        self.widgets = []

        def label(title):
            tk.Label(form,text=title,fg=INK,bg='white',anchor='w').pack(fill='x',pady=(8,3))

        def entry(title,var,action=None):
            label(title)
            row = tk.Frame(form,bg='white')
            row.pack(fill='x')
            box = ttk.Entry(row,textvariable=var,width=32)
            box.pack(side='left',expand=True,fill='x')
            self.widgets.append(box)
            if action:
                button = ttk.Button(row,text='选择…',command=action,width=6)
                button.pack(side='right',padx=(6,0))
                self.widgets.append(button)

        entry('GPX 路线 · 单个连续段',self.gpx,self.choose_route)
        entry('保存位置',self.output,self.choose_output)
        label('生成内容')
        self.combo = ttk.Combobox(form,values=list(CHOICES),state='readonly',textvariable=self.choice)
        self.combo.pack(fill='x')
        entry('路线单侧覆盖宽度（米）',self.width)
        entry('手表可用空间（KiB，可留空）',self.free)
        options = tk.Frame(form,bg='white')
        options.pack(anchor='w',pady=(10,3))
        offline = tk.Checkbutton(options,text='只用本地缓存',variable=self.offline,bg='white',fg=INK)
        offline.pack(side='left')
        fine = tk.Checkbutton(options,text='要求 20 米等高距',variable=self.fine,bg='white',fg=INK)
        fine.pack(side='left')
        self.widgets.append(fine)
        self.widgets.append(offline)
        labels = tk.Checkbutton(form,text='优先沿路线标注海拔（单条路线包）',
                                variable=self.route_labels,bg='white',fg=INK)
        labels.pack(anchor='w')
        self.widgets.append(labels)
        regional = tk.Checkbutton(form,text='使用北京全市路网提取文件',variable=self.beijing,bg='white',fg=INK)
        regional.pack(anchor='w',pady=(0,5))
        self.widgets.append(regional)
        tk.Label(form,text='联网时可能发送路线范围与高程瓦片编号。\n原始 GPX 留在本机，安装包包含路线。',justify='left',
                 bg='white',fg='#516967').pack(anchor='w')
        self.go = ttk.Button(form,text='生成地图',style='Go.TButton',command=self.start)
        self.go.pack(fill='x',pady=(15,4))
        self.widgets.append(self.go)
        self.canvas = tk.Canvas(view,width=420,height=292,bg='#101e23',highlightthickness=0)
        self.canvas.pack()
        self.placeholder()
        self.details = tk.Label(view,text='选择 GPX 后生成预览或安装包。\n建议使用数据字段保留原厂活动记录。',
                                justify='left',anchor='nw',wraplength=420,bg='white',fg=INK)
        self.details.pack(anchor='w',pady=(12,8),expand=True)
        self.open_button = ttk.Button(view,text='打开结果文件夹',command=self.open_folder,state='disabled')
        self.open_button.pack(fill='x',side='bottom')
        self.status = tk.Label(root,bg=PAPER,fg=GREEN,anchor='w',justify='left',wraplength=840)
        self.status.pack(fill='x',padx=22,pady=(0,12))
        self.status.config(text='开发测试版  ·  请勿作为唯一导航工具')

    def placeholder(self):
        self.canvas.delete('all')
        self.canvas.create_text(210,145,text='路线预览',fill='#addbce',font=(self.face,15))

    def choose_route(self):
        name = filedialog.askopenfilename(filetypes=[('GPX','*.gpx *.GPX'),('全部文件','*')])
        if name:
            self.gpx.set(name)

    def choose_output(self):
        name = filedialog.askdirectory()
        if name:
            self.output.set(name)

    def start(self):
        if self.busy:
            return
        try:
            gpx = Path(self.gpx.get()).expanduser()
            if not gpx.is_file() or not self.output.get().strip():
                raise ValueError('请选择 GPX 文件和保存位置')
            if not self.width.get().isdecimal() or not 1<=int(self.width.get())<=2000:
                raise ValueError('请输入 1 到 2000 之间的整数米数')
            mode = CHOICES[self.choice.get()]
            free = self.free.get().strip() if mode!='preview' else ''
            if free and not free.isdecimal():
                raise ValueError('可用空间请填写非负整数 KiB 或留空')
            basemap=None
            if mode=='combined' and self.route_labels.get():
                raise ValueError('北京底图合并版请取消“优先沿路线标注海拔”，以免遮挡底图道路')
            if mode=='combined':
                folder=filedialog.askdirectory(title='选择北京四米底图构建目录（包含 report.json 和 tiles）')
                if not folder:
                    return
                basemap=Path(folder)
                if not (basemap/'report.json').is_file() or not (basemap/'tiles/bitmaps.xml').is_file():
                    raise ValueError('请先生成北京全市四米底图，再选取构建目录')
                mode='beta'
            args = dict(gpx=gpx,corridor=int(self.width.get()),offline=self.offline.get(),
                        build=mode!='preview',target={'preview':'both','beta':'field'}.get(mode,mode),
                        beijing=self.beijing.get() or basemap is not None,beta=mode=='beta',basemap=basemap,
                        interval=20 if self.fine.get() else None,route_labels=self.route_labels.get(),
                        free_kib=int(free) if free else None,output=Path(self.output.get()).expanduser(),
                        progress=lambda msg:self.events.put(('progress',msg)))
        except ValueError as exc:
            self.status.config(text=str(exc),fg='#ae351b')
            return
        self.busy = True
        self.placeholder()
        self.details.config(text='正在处理，请保留本窗口。')
        for widget in [*self.widgets,self.combo,self.open_button]:
            widget.config(state='disabled')
        self.status.config(text='正在准备…',fg=GREEN)
        Thread(target=self.worker,args=(args,)).start()
        self.root.after(100,self.poll)

    def worker(self,args):
        try:
            result = prepare(**args)
            self.events.put(('done',result))
        except subprocess.CalledProcessError as exc:
            program = Path(exc.cmd[0]).name
            text = '地图下载失败，请检查网络或稍后重试' if program=='curl' else '编译或签名失败，请检查 SDK、设备包与签名配置'
            self.events.put(('error',f'{text}（{program}，退出码 {exc.returncode}）'))
        except Exception as exc:
            self.events.put(('error',str(exc)))

    def poll(self):
        try:
            event,value = self.events.get_nowait()
        except Empty:
            self.root.after(100,self.poll)
            return
        if event=='progress':
            self.status.config(text=value)
            self.root.after(50,self.poll)
            return
        self.busy = False
        for widget in self.widgets:
            widget.config(state='normal')
        self.combo.config(state='readonly')
        if event=='error':
            self.details.config(text='未生成新结果，之前的安装包仍保留。')
            self.status.config(text=value,fg='#ae351b')
            return
        self.result = value.resolve()
        with Image.open(value/'preview.png') as image:
            image.thumbnail((420,292),Image.Resampling.LANCZOS)
            # 缩略图里细线会被背景稀释，仅提升预览亮度，安装包保留原始配色。
            self.image = ImageTk.PhotoImage(image.convert('RGB').point(lambda c:min(255,c*1.7)))
        self.canvas.delete('all')
        self.canvas.create_image(210,146,image=self.image)
        report = json.loads((value/'report.json').read_text(encoding='utf-8'))
        self.details.config(text=summary(report))
        self.status.config(text='已保存  '+str(self.result))
        self.open_button.config(state='normal')

    def open_folder(self):
        try:
            if sys.platform=='win32':
                os.startfile(self.result)
            else:
                subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(self.result)])
        except OSError as exc:
            self.status.config(text=str(exc),fg='#ae351b')

    def close(self):
        if self.busy:
            self.status.config(text='仍在处理，完成后即可关闭窗口。')
        else:
            self.root.destroy()


if __name__=='__main__':
    root = tk.Tk()
    # 某些自带 Tk 的 Linux Python 仅支持 X 核心字体，无法显示系统中文字体。
    system_python = Path('/usr/bin/python3')
    if (sys.platform.startswith('linux') and not set(CJK_FONTS).intersection(font.families(root))
            and system_python.is_file() and Path(sys.executable).resolve()!=system_python.resolve()):
        probe = ('import tkinter as t, tkinter.font as f, numpy, contourpy, PIL.ImageTk, sys; '
                 'r=t.Tk(); sys.exit(not bool(set(sys.argv[1:]).intersection(f.families(r))))')
        if subprocess.run([system_python,'-c',probe,*CJK_FONTS],capture_output=True).returncode==0:
            root.destroy()
            os.execl(str(system_python),str(system_python),str(Path(__file__).resolve()))
    Manager(root)
    root.mainloop()
