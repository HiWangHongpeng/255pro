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


def smooth(z, radius):
    # 25 米等距采样时，半径 2 和 5 分别覆盖中心前后 50 和 125 米。
    ramp = np.arange(1,radius+2,dtype=float)
    weights = np.r_[ramp,ramp[-2::-1]]
    h = np.convolve(np.pad(z,radius,mode='edge'),weights/weights.sum(),'valid')
    h[0],h[-1] = z[0],z[-1]
    return h


def remaining_gain(h):
    return np.r_[np.cumsum(np.maximum(0,np.diff(h))[::-1])[::-1],0]


def repeated_slopes(z,base):
    """在约 500 米窗口内检查前后两个约 100 米坡段是否反向。"""
    def mean(v):
        return np.convolve(np.pad(v,10,mode='reflect'),np.ones(21)/21,'valid')

    delta = base[4:]-base[:-4]
    a,b = delta[:-4],delta[4:]
    power = mean(a*a+b*b)/2
    reversal = -mean(a*b)/np.maximum(power,1e-9)
    # 少量起伏、微小噪声不应改变全程的滤波方式。
    dense = (reversal>.1) & (power>=9)
    if np.mean(dense)<.7:
        # 混合路线只在连续约两公里以反复短坡为主时局部启用。
        if len(dense)<81:
            return None
        local = np.convolve(dense & (power>=36),np.ones(81)/81,'valid')
        if local.max()<.7:
            return None
        coverage = np.pad(local,40,mode='edge')
        blend = np.clip((coverage-.3)/.4,0,1)
    else:
        blend = None
    weight = np.clip(reversal*1.8,0,.9)*np.clip((np.sqrt(power)-2)/2,0,1)
    # 五点二次 Savitzky-Golay。局部反向越明显，保留的峰谷越多。
    window = np.lib.stride_tricks.sliding_window_view(np.pad(z,2,mode='edge'),5)
    curve = window @ (np.array([-3,12,17,12,-3])/35)
    curve = np.clip(curve,window.min(axis=1),window.max(axis=1))
    detail = base+np.pad(weight,4,mode='edge')*(curve-base)
    if blend is None:
        result = detail
    else:
        flat = np.clip((3-np.sqrt(power))/1.5,0,1)
        background = base+np.pad(flat,4,mode='edge')*(smooth(z,5)-base)
        result = background+np.pad(blend,4,mode='edge')*(detail-background)
    result[0],result[-1] = z[0],z[-1]
    return result, "short_slopes" if blend is None else "mixed_slopes"


def analyze(x,z,*,diagnostics=None):
    z = np.asarray(z,dtype=float)
    if not np.isfinite(z).all() or np.min(z)<-500 or np.max(z)>9000:
        raise ValueError('高程缺测或无效')
    base = smooth(z,2)
    # 先判定密集短坡，再沿用原来的全程低起伏降噪规则。
    low = bool(np.ptp(base)<30)
    raw_up = remaining_gain(z)[0]
    base_up = remaining_gain(base)[0]
    unstable = raw_up>0 and base_up<raw_up*2/3
    h,mode = base,'triangle5'
    if low and len(z)>=41 and x[-1]>=1000:
        short = repeated_slopes(z,base)
        if short is not None:
            h,mode = short
        elif unstable and all(np.quantile(abs(base[n:]-base[:-n]),.9)<10 for n in (4,8)):
            h,mode = smooth(z,5),'triangle11'
    remaining = remaining_gain(h)
    if diagnostics is not None:
        diagnostics.update(low_relief=low,filter_mode=mode,filter_points=11 if mode in ("triangle11","mixed_slopes") else 5,
                           raw_ascent_m=round(float(raw_up)),baseline_ascent_m=round(base_up))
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
    diagnostics = {}
    h,remaining,grade,hills = analyze(x,heights(dem,lon,lat),diagnostics=diagnostics)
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
    low_relief = diagnostics["low_relief"]
    report = dict(**diagnostics,quarter_remaining_m=checkpoints(packed),
                  ascent_m=round(remaining[0]),sample_count=len(x),
                  min_m=round(h.min()),max_m=round(h.max()),
                  climbs=[dict(zip(('start_m','end_m','route_gain_after_m','avg_pct','level'),c)) for c in hills])
    (folder.parent/'climbs.json').write_text(json.dumps(report,indent=2)+'\n')
    return (f' const LOW_RELIEF={str(low_relief).lower()};\n'
            f' const STEPS={len(x)-1}; const ASCENT={packed[0]//1000};\n'
            f' function slopes() {{ return [{",".join(ids)}]; }}\n'
            f' function hills() {{ return {[v for hill in hills for v in hill]}; }}\n'
            f' function profile() {{ return {graph}; }}\n')
