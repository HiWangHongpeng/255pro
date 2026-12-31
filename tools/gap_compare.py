"""在同一条短测路线的不同趟次中，按实际经过的位置筛查定位长间隔。

坐标索引只在本地使用。报告中的时间均相对该趟首次启动，不跨活动对齐秒数。
"""
from collections import Counter, defaultdict
from itertools import product
import math

from tools.activity_fit import distance_m

RADIUS = 8
OFFSET = 20
MIN_MOVE = 5
SEARCH_S = 60
VISIT_S = 30
NEIGHBORS = tuple(product((-1, 0, 1), repeat=3))


def cell(point):
    # 在地心三维网格中查邻格，避免经度换日线及高纬的断点。
    lat, lon = map(math.radians, point)
    r = 6371000/RADIUS
    return (math.floor(r*math.cos(lat)*math.cos(lon)),
            math.floor(r*math.cos(lat)*math.sin(lon)), math.floor(r*math.sin(lat)))


class Track:
    def __init__(self, losses=()):
        self.losses = tuple(losses)
        self.repeats = ()
        self.jumps = ()
        self.points = []
        self.times = []
        self.windows = []
        self.grid = defaultdict(list)
        self.index = {}

    def capture(self, active, windows):
        origin = windows[0][0]
        self.windows = [((a-origin)/1000, (b-origin)/1000) for a,b in windows]
        for m in active:
            if m.position_lat is None or m.position_long is None:
                continue
            point = m.position_lat, m.position_long
            t = (m.timestamp-origin)/1000
            i = len(self.times)
            self.index[t] = None if t in self.index else i
            self.grid[cell(point)].append(i)
            self.times.append(t)
            self.points.append(point)

    def mark_steps(self, steps):
        # 任一侧的参照范围触及大位移就不把它用作位置连续的依据。
        self.jumps = [(r['start_s'],r['end_s']) for r in steps.get('jumps',())]
        self.jumps.extend((r['end_s'],r['next_start_s']) for r in steps.get('splits',())
                          if r['status']=='jump')

    def visit(self, point):
        """同一地点必须只经过一次。回头、反复穿过半径边界或久停时不作推断。"""
        x,y,z = cell(point)
        near = sorted(i for a,b,c in NEIGHBORS
                      for i in self.grid.get((x+a,y+b,z+c), ())
                      if distance_m(point, self.points[i]) <= RADIUS)
        if not near:
            return None, 'missing'
        first, last = near[0], near[-1]
        if last-first+1 != len(near) or self.times[last]-self.times[first] > VISIT_S:
            return None, 'ambiguous'
        return (first,last), None

    def flank(self, i, step):
        for j in range(i+step, len(self.times) if step>0 else -1, step):
            if abs(self.times[j]-self.times[i]) > SEARCH_S:
                break
            d = distance_m(self.points[i], self.points[j])
            if d >= OFFSET:
                return self.points[j] if d <= 2*OFFSET else None
        return None

    def interruption(self, a, b):
        if not any(lo <= a < b <= hi for lo,hi in self.windows):
            return 'pause'
        if any(lo <= b and hi >= a for lo,hi in self.losses):
            return 'loss'
        if any(lo <= b and hi >= a for lo,hi in self.repeats):
            return 'repeat'
        if any(lo <= b and hi >= a for lo,hi in self.jumps):
            return 'jump'
        return None

    def bracket(self, left, right):
        before, err = self.visit(left)
        if err:
            return None, err
        after, err = self.visit(right)
        if err:
            return None, err
        if before[1] >= after[0]:
            return None, 'order'
        lo,hi = before[0],after[1]
        err = self.interruption(self.times[lo], self.times[hi])
        if err:
            return None, err
        if any(self.index[self.times[i]] is None for i in range(lo,hi+1)):
            return None, 'duplicate'
        return (lo,hi), None


def anchors(track, gap):
    a,b = gap['start_s'],gap['end_s']
    interrupted = track.interruption(a,b)
    if interrupted:
        return None, interrupted
    if a not in track.index or b not in track.index:
        return None, 'edge'
    i,j = track.index[a],track.index[b]
    if i is None or j is None:
        return None, 'duplicate'
    if distance_m(track.points[i],track.points[j]) < MIN_MOVE:
        return None, 'near_static'
    for k in (i,j):
        _, err = track.visit(track.points[k])
        if err:
            return None, err
    left,right = track.flank(i,-1),track.flank(j,1)
    if left is None or right is None:
        return None, 'short'
    if distance_m(left, right) <= 2*RADIUS:
        return None, 'order'
    span, err = track.bracket(left,right)
    if err:
        return None, err
    if not span[0] < i < j < span[1]:
        return None, 'order'
    return (left, track.points[i], track.points[j], right), None


def compare_span(reference, points):
    left, start, end, right = points
    span, err = reference.bracket(left,right)
    if err:
        return dict(status=err)
    i,j = span
    times = reference.times
    largest = max(times[k+1]-times[k] for k in range(i,j))
    result = dict(start_s=times[i], end_s=times[j], max_gap_s=largest, fixes=j-i+1)
    if largest > 5:
        return dict(result, status='nearby_gap')
    # 内侧两个圆可能相交。两端都要有更靠近自身的样本，且按同一方向经过。
    visits = []
    for point,other in ((start,end),(end,start)):
        bounds, err = reference.visit(point)
        if err:
            return dict(result, status=err+'_inside')
        lo,hi = bounds
        hits = [k for k in range(max(lo,i+1), min(hi+1,j))
                if distance_m(point,reference.points[k]) < distance_m(other,reference.points[k])]
        if not hits:
            return dict(result, status='missing_inside')
        visits.append(hits)
    if visits[0][-1] >= visits[1][0]:
        return dict(result, status='order')
    return dict(result, status='continuous')


def compare_runs(runs, tracks):
    """仅报告观测差异。每条字段间隔须与所有 stock 活动比较，不能择优配对。"""
    controls = [r['run_id'] for r in runs if r['mode']=='stock']
    fields = [r for r in runs if r['mode']=='field']
    rows = []
    for run in fields:
        name = run['run_id']
        for n, gap in enumerate(run['fit']['position_gaps'],1):
            row = dict(run_id=name, gap=n, start_s=gap['start_s'], end_s=gap['end_s'],
                       timer_s=gap['timer_s'])
            points, err = anchors(tracks[name], gap)
            if err:
                row.update(status='unresolved', reason=err)
            else:
                checks = {key:compare_span(tracks[key],points) for key in controls}
                states = {r['status'] for r in checks.values()}
                status = 'unresolved'
                if 'nearby_gap' in states:
                    status = 'nearby_gap'
                elif states == {'continuous'}:
                    status = 'check_first' if len(controls)>=2 else 'one_control'
                row.update(status=status, controls=checks)
            rows.append(row)
    return dict(control_runs=controls, field_runs=[r['run_id'] for r in fields],
                radius_m=RADIUS, offset_m=OFFSET, min_move_m=MIN_MOVE,
                search_s=SEARCH_S, visit_s=VISIT_S,
                counts=dict(Counter(row['status'] for row in rows)), details=rows)
