"""把普通字段和诊断字段的屏幕观测按同一时间轴绘制。"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def draw(report, font):
    image = Image.new('RGB',(1260,610),'white')
    canvas = ImageDraw.Draw(image)
    ink, muted = '#172f43','#456174'
    fonts = {}
    def text(x,y,value,size=18,color=ink,anchor='lm'):
        if size not in fonts:
            fonts[size] = ImageFont.truetype(str(font),size)
        canvas.text((x,y),value,font=fonts[size],fill=color,anchor=anchor)

    def pos(ms):
        return 140+round(6.6*ms/1000)

    text(38,42,'香港路线压力回放中的定位画面',32)
    text(1210,42,'FR255    /    断网模拟器    /    每秒一个输入点',18,muted,'rm')
    text(38,103,'经过时间',17,muted)
    for t in range(0,161,20):
        x = pos(t*1000)
        text(x,103,f'{t} s',17,muted,'mm')
        canvas.line((x,122,x,452),fill='#dce6ec')
    for start,end,title,color in [(25,36,'暂停指令','#fae4d3'),(66,76,'断开输入','#e1e6ed')]:
        a,b = pos(start*1000),pos(end*1000)
        canvas.rectangle((a,123,b,452),fill=color)
        text((a+b)//2,139,title,15,ink,'mm')
    for name,label,color,baseline in [('ordinary','普通字段','#00726a',285),
                                      ('diagnostic','诊断字段','#37539a',452)]:
        data = report['runs'][name]['screen']
        text(38,baseline-53,label,19,color)
        text(38,baseline-26,'0 ms',15,muted)
        text(38,baseline-110,'1,000 ms',15,muted)
        for value in (0,500,1000):
            y = baseline-round(.11*value)
            canvas.line((140,y,pos(163000),y),fill='#d5dfe6')
        for _,screen,clock,delta in data['observations']:
            if delta is None:
                continue
            x,y = pos(screen),baseline-round(.11*delta)
            canvas.ellipse((x-3,y-3,x+3,y+3),fill=color)
        summary = data['screen_minus_label']
        text(1210,baseline-133,f"配对 {summary['count']} 点    P95 {summary['p95_ms']} ms",
             17,color,'rm')
        for (t,flag),(end,_) in zip(data['marker_changes'],data['marker_changes'][1:]):
            if flag:
                canvas.rectangle((pos(t),baseline+9,pos(end),baseline+14),fill=color)
    text(38,513,'圆点表示路线画面首次匹配与播放器出现对应秒数的时间差。横条表示屏幕中心可见红点。',19)
    text(38,557,'未能配对的点不计入 P95。播放器刻度从约 14 秒开始采集。结果不能代表真机定位延迟。',18,muted)
    return image


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('png',type=Path)
    parser.add_argument('--font',type=Path,default='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
    args = parser.parse_args()
    draw(json.loads(args.report.read_text()),args.font).save(args.png)
