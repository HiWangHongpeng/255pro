"""按相同的经过时间比较四种轨迹的原始 FIT 计时事件。"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def draw(result,font):
    image = Image.new('RGB',(1340,796),'white')
    dc = ImageDraw.Draw(image)
    ink, muted, line = '#152f44','#456174','#dce6ec'
    green, orange, blue = '#007568','#b83f14','#405fac'
    fonts = {}

    def text(x,y,label,size=19,color=ink,anchor='lm'):
        if size not in fonts:
            fonts[size] = ImageFont.truetype(str(font),size)
        dc.text((x,y),label,font=fonts[size],fill=color,anchor=anchor)

    def x(sec):
        return 258+round(14*sec)

    def point(cx,cy,kind):
        if kind=='distance':
            dc.polygon([(cx,cy-9),(cx+8,cy),(cx,cy+9),(cx-8,cy)],fill=blue)
        elif kind==0:
            dc.ellipse((cx-8,cy-8,cx+8,cy+8),fill=green)
        elif kind in (1,4):
            dc.rectangle((cx-7,cy-7,cx+7,cy+7),fill=orange)
        else:
            raise ValueError('未知事件类型')

    text(34,44,'同样的暂停操作，FIT 记录了哪些事件？',32)
    text(1305,46,'FR255    /    断网模拟器    /    每秒一个输入点',18,muted,'rm')
    for left,kind,title in [(44,0,'启动或恢复'),(238,4,'停止计时'),(411,'distance','距离自动圈')]:
        point(left,103,kind)
        text(left+18,103,title)
    dc.rectangle((595,93,629,113),fill='#f8ecd7')
    text(639,103,'计划暂停区间')
    text(1305,103,'右列为各次按键附近符合预期的事件数',17,muted,'rm')
    for a,b in ((24,32),(44,52)):
        dc.rectangle((x(a),169,x(b),692),fill='#f8ecd7')
    text(34,150,'输入变化',17,muted)
    text(159,150,'字段',17,muted)
    text(1235,150,'按键配对',17,muted,'mm')
    for t in (0,8,16,24,32,44,52,61):
        text(x(t),150,f'{t} s',17,muted,'mm')
        dc.line((x(t),169,x(t),692),fill=line)
    for i,(case,title) in enumerate([('steady','匀速'),('prior','仅出发跳点'),
                                     ('burst','仅暂停附近'),('both','两段均跳点')]):
        top = 170+132*i
        dc.line((34,top,1305,top),fill=line)
        text(34,top+66,title)
        for j,(tag,label) in enumerate([('map','地图'),('control','纯计时')]):
            y = top+37+j*59
            row = result['trials'][case][tag]
            audit = row['timer_audit']
            text(159,y,label,18,muted)
            dc.line((x(0),y,x(62),y),fill='#bdccd6',width=2)
            for event in audit['events']:
                t = event['at_s']
                point(x(t),y,event['event_type'])
                if t:
                    text(x(t),y-19,f'{t:g}',15,muted,'mm')
            for lap in audit['laps']:
                if lap['trigger']==2:
                    point(x(lap['at_s']),y,'distance')
            matched = sum(a['matched'] for a in row['alignment']['requests'])
            text(1235,y,f'{matched} / 5',20,ink if matched==5 else orange,'mm')
    dc.line((34,698,1305,698),fill=line)
    text(34,731,'以首个计时事件为零点。按键配对只核对两次暂停、两次恢复和最终停止，允许误差两秒。',18)
    text(34,766,'图中保留连续停止事件。按键配对齐全仍需复核累计时长、位置和活动摘要。',18,muted)
    return image


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('png',type=Path)
    parser.add_argument('--font',type=Path,default='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
    args = parser.parse_args()
    draw(json.loads(args.report.read_text()),args.font).save(args.png)
