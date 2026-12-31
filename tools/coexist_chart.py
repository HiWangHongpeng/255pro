"""根据模拟器对照摘要绘制计时轴。仅使用经过秒数，不显示坐标。"""
import argparse
import json
from pathlib import Path

from PIL import Image,ImageDraw,ImageFont

TITLES = {'interrupted':'停播 · 分批','pause':'仅暂停分圈',
          'continuous':'连续计时','repeat':'停播 · 同步'}


def draw(trials,font_path):
    image = Image.new('RGB',(1280,764),'white')
    dc = ImageDraw.Draw(image)
    ink,muted = '#132e42','#486175'
    color = {'map':'#006f69','control':'#3256a0'}
    gap,edge,pause,loss = '#d04820','#923e99','#d5dde5','#c4ecf5'
    fonts = {}

    def label(x,y,text,size=18,fill=ink,anchor='lm'):
        if size not in fonts:
            fonts[size] = ImageFont.truetype(str(font_path),size)
        dc.text((x,y),text,font=fonts[size],fill=fill,anchor=anchor)

    def x(t):
        return 235+round(t*8)

    label(32,42,'原厂活动 FIT 中的位置间隔',32)
    label(1245,42,'FR255   /   断网模拟器',19,muted,'rm')
    for left,col,name in [(32,color['map'],'地图字段定位'),(231,color['control'],'纯计时字段定位'),
                          (440,gap,'两次定位相隔超过 5 秒'),(724,edge,'末点至停止超过 5 秒'),
                          (992,pause,'活动暂停'),(1132,loss,'GPX 停播')]:
        dc.rectangle((left,88,left+19,101),fill=col)
        label(left+29,94,name,17)
    label(32,146,'回放条件',17,muted)
    label(1246,146,'位置数',17,muted,'rm')
    for t in [0,15,30,45,60,75,90,105,115]:
        label(x(t),146,str(t)+'s',16,muted,'mm')
    for i,(key,title) in enumerate(TITLES.items()):
        top = 171+i*128
        dc.rectangle((18,top,1261,top+120),fill='#f3f7fa' if i%2==0 else '#f9fafb')
        label(31,top+59,title,19)
        for t in [0,15,30,45,60,75,90,105,115]:
            dc.line((x(t),top,x(t),top+120),fill='#dfe8ee',width=1)
        for j,field in enumerate(('map','control')):
            row = trials[key][field]
            y = top+34+j*52
            actions = row['decoded']['actions']
            label(208,y,'地图' if not j else '计时',18,color[field],'rm')
            label(1238,y,str(row['timer_gps']),21,color[field],'rm')
            dc.line((x(0),y,x(actions['stop'][0]),y),fill='#9aadb8',width=2)
            for spans,col in [(zip(actions['pause'],actions['resume'],strict=True),pause),
                              (row['gap_context']['observed_losses_s'],loss)]:
                for a,b in spans:
                    dc.rectangle((x(a),y-21,x(b),y+21),fill=col)
            for g in row['gap_context']['details']:
                a,b = g['start_s'],g['end_s']
                col = gap if g['kind']=='between_fixes' else edge
                dc.line((x(a),y,x(b),y),fill=col,width=5)
            for t,_ in row['fixes']:
                dc.line((x(t),y-12,x(t),y+12),fill=color[field],width=3)
    label(32,719,'横轴为从启动计时起算的经过秒数，包含暂停。每条竖线表示一条计时内定位记录。',19,muted)
    return image


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('image',type=Path)
    parser.add_argument('--font',default='NotoSansCJK-Regular.ttc')
    args = parser.parse_args()
    draw(json.loads(args.report.read_text())['trials'],args.font).save(args.image)
