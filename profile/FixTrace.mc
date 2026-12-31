import Toybox.System;

// 仅供模拟器诊断。保留原有回调、质量判定、导航和过期逻辑，不记录经纬度。
class FixTrace extends TrailMap {
    var previous as Toybox.Lang.Array or Null = null;
    function initialize() { TrailMap.initialize(); }

    function receiveFix(location,quality) {
        var now = System.getTimer();
        TrailMap.receiveFix(location,quality);
        var point = (location==null ? null : location.toDegrees()) as Toybox.Lang.Array or Null;
        var same = point!=null && previous!=null &&
                   point[0]==previous[0] && point[1]==previous[1];
        previous = point;
        System.println("FIX49,"+now+","+quality+","+(point!=null ? 1 : 0)+","+
                       (same ? 1 : 0)+","+(fix!=null ? 1 : 0));
    }

    function expire(now) {
        var result = TrailMap.expire(now);
        if (result) { System.println("EXP49,"+now+","+(now-lastFix)); }
        return result;
    }

    function render(dc) {
        TrailMap.render(dc);
        System.println("DRAW49,"+System.getTimer()+","+(fix!=null ? 1 : 0));
    }
}
