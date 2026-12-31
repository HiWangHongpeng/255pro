"""按 GPX 水平里程采样 DEM，生成离线爬坡计划。"""
import json
import math
import numpy as np


def resample(route, distances):
    length = distances[-1]
    if length < 1 or length > 200000:
        raise ValueError('路线超出爬坡计算范围')
    x = np.linspace(0,length,math.ceil(length/25)+1)
    return x, *(np.interp(x,distances,col) for col in np.asarray(route).T)


def heights(dem,lon,lat):
    with np.load(dem) as data:
        w,s,e,n = data['bounds']
        z = data['z']
    u = (lon-w)/(e-w)*(z.shape[1]-1)
    v = (n-lat)/(n-s)*(z.shape[0]-1)
    if not ((u>=0)&(v>=0)&(u<=z.shape[1]-1)&(v<=z.shape[0]-1)).all():
        raise ValueError('爬坡采样超出 DEM')
    i = np.minimum(u.astype(int),z.shape[1]-2)
    j = np.minimum(v.astype(int),z.shape[0]-2)
    a,b = u-i,v-j
    return ((1-b)*((1-a)*z[j,i]+a*z[j,i+1])+b*((1-a)*z[j+1,i]+a*z[j+1,i+1]))


def analyze(x,z):
    if not np.isfinite(z).all() or np.min(z)<-500 or np.max(z)>9000:
        raise ValueError('高程缺测或无效')
    # 三角窗平滑，保留起终点的真实高程。
    h = np.convolve(np.pad(z,2,mode='edge'),np.array([1,2,3,2,1])/9,'valid')
    h[0],h[-1] = z[0],z[-1]
    remaining = np.r_[np.cumsum(np.maximum(0,np.diff(h))[::-1])[::-1],0]
    lo,hi = np.maximum(0,x-50),np.minimum(x[-1],x+50)
    grade = 100*(np.interp(hi,x,h)-np.interp(lo,x,h))/(hi-lo)
    hills = []

    def finish(a,b):
        gain = h[b]-h[a]
        length = x[b]-x[a]
        if length<150 or gain<30 or gain<length*.03:
            return
        avg = gain*100/length
        score = gain*max(1,avg/8)
        level = 1+sum(score>=boundary for boundary in (75,150,300,600))
        hills.append([round(x[a]),round(x[b]),round(remaining[b]),round(avg),int(level)])

    valley = peak = 0
    for i in range(1,len(h)):
        if h[i]>=h[peak]:
            peak=i
        elif h[peak]-h[i]>=12 or h[i]<h[valley]:
            finish(valley,peak)
            valley=peak=i
    finish(valley,peak)
    return h,remaining,grade,hills


def checkpoints(packed):
    # 与 ClimbPlan.update 在整四分位处的最近样本规则一致，半格向前。
    return [packed[((len(packed)-1)*q+2)//4]//1000 for q in range(4)]


def export_climbs(folder,dem,route,distances):
    x,lon,lat = resample(route,distances)
    h,remaining,grade,hills = analyze(x,heights(dem,lon,lat))
    if len(hills)>64 or np.max(abs(grade))>=499:
        raise ValueError('爬坡数量或坡度超出编码范围')
    packed = (np.rint(remaining).astype(int)*1000+500+np.rint(grade).astype(int)).tolist()
    samples = np.interp(np.linspace(0,x[-1],81),x,h)
    graph = np.rint((samples-h.min())*100/max(1,np.ptp(h))).astype(int).tolist()
    ids = []
    resources = ['<jsonDataResources>']
    for i in range(0,len(packed),128):
        ids.append('Rez.JsonData.slope'+str(i))
        resources.append(f'<jsonData id="slope{i}">{packed[i:i+128]}</jsonData>')
    resources.append('</jsonDataResources>')
    (folder/'slopes.xml').write_text('\n'.join(resources))
    low_relief = bool(np.ptp(h)<30)
    report = dict(low_relief=low_relief,quarter_remaining_m=checkpoints(packed),
                  ascent_m=round(remaining[0]),sample_count=len(x),
                  min_m=round(h.min()),max_m=round(h.max()),
                  climbs=[dict(zip(('start_m','end_m','route_gain_after_m','avg_pct','level'),c)) for c in hills])
    (folder.parent/'climbs.json').write_text(json.dumps(report,indent=2)+'\n')
    return (f' const LOW_RELIEF={str(low_relief).lower()};\n'
            f' const STEPS={len(x)-1}; const ASCENT={packed[0]//1000};\n'
            f' function slopes() {{ return [{",".join(ids)}]; }}\n'
            f' function hills() {{ return {[v for hill in hills for v in hill]}; }}\n'
            f' function profile() {{ return {graph}; }}\n')
