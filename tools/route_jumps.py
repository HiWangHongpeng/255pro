"""用规划路线筛查相邻定位是否落在相距很远的里程段。只输出相对时间和距离。"""
from collections import Counter, defaultdict
from itertools import product
import math

from tools.activity_fit import distance_m

EARTH = 6371000
STEP = 4
RADIUS = 12
CELL = RADIUS+STEP/2
NEIGHBORS = tuple(product((-1,0,1),repeat=3))
MAX_SECONDS = 15
MAX_MOVE = 80
MIN_JUMP = 150


def xyz(point):
    lat,lon = map(math.radians,point)
    a = EARTH*math.cos(lat)
    return (a*math.cos(lon),a*math.sin(lon),EARTH*math.sin(lat))


def cell(p):
    return tuple(math.floor(x/CELL) for x in p)


class CourseIndex:
    """在球面短弧上等距采样。三维网格避免换日线和极区经度不连续。"""
    def __init__(self,route):
        self.grid = defaultdict(list)
        self.length = 0.
        start = xyz(route[0])
        self.grid[cell(start)].append((0.,start))
        for a,b in zip(route,route[1:]):
            span = distance_m(a,b)
            if span==0:
                continue
            if self.length+span>1_000_000:
                raise ValueError('规划路线超过 1,000 公里')
            end = xyz(b)
            count = math.ceil(span/STEP)
            angle = span/EARTH
            denom = math.sin(angle)
            for i in range(1,count+1):
                f = i/count
                left,right = math.sin((1-f)*angle)/denom,math.sin(f*angle)/denom
                p = tuple(left*x+right*y for x,y in zip(start,end))
                self.grid[cell(p)].append((self.length+span*f,p))
            self.length += span
            start = end
        if self.length<120:
            raise ValueError('规划路线不足 120 米')

    def candidates(self,point):
        p = xyz(point)
        x,y,z = cell(p)
        found = []
        close = False
        for i,j,k in NEIGHBORS:
            for along,q in self.grid.get((x+i,y+j,z+k),()):
                d = math.dist(p,q)
                if d<=CELL:
                    found.append(along)
                    close |= d<=RADIUS
        # 必须有近处样点。额外保留 2 米范围内的候选，避免漏掉交叉路段。
        return sorted(found) if close else []


def lower_bound(left,right):
    """两个有序候选集间的最小里程差。每端再扣半个采样间隔。"""
    i = j = 0
    best = math.inf
    while i<len(left) and j<len(right):
        a,b = left[i],right[j]
        best = min(best,abs(a-b))
        if best<=STEP:
            return 0.
        if a<b:
            i += 1
        else:
            j += 1
    return best-STEP


def screen(index,fixes,windows):
    """fixes 为计时内的 (相对秒, 位置)，windows 为原始计时事件的毫秒区间。"""
    origin = windows[0][0]
    spans = [((a-origin)/1000,(b-origin)/1000) for a,b in windows]
    counts = Counter(t for t,_ in fixes)
    skipped = Counter()
    jumps = []
    window = checked = 0
    prior = None
    for t,p in fixes:
        if prior is not None and t<prior[0]:
            raise ValueError('计时定位顺序异常')
        while window<len(spans) and t>spans[window][1]:
            window += 1
        if window==len(spans) or t<spans[window][0]:
            raise ValueError('输入包含计时区间外的定位')
        options = index.candidates(p)
        if prior is not None:
            a,q,before = prior
            elapsed = t-a
            if counts[t]!=1 or counts[a]!=1:
                skipped['duplicate'] += 1
            elif a<spans[window][0]:
                skipped['pause'] += 1
            elif elapsed>MAX_SECONDS:
                skipped['time'] += 1
            elif not options or not before:
                skipped['outside'] += 1
            else:
                move = distance_m(q,p)
                if move>MAX_MOVE:
                    skipped['far'] += 1
                else:
                    checked += 1
                    minimum = lower_bound(before,options)
                    limit = max(MIN_JUMP,move+30+6*elapsed)
                    if minimum>limit:
                        jumps.append(dict(start_s=a,end_s=t,move_m=round(move,2),
                                          min_course_m=round(minimum,2),limit_m=round(limit,2)))
        prior = t,p,options
    return dict(positions=len(fixes),checked_pairs=checked,skipped=dict(skipped),jumps=jumps,
                step_m=STEP,radius_m=RADIUS,max_seconds=MAX_SECONDS,max_move_m=MAX_MOVE)
