import Toybox.System;

// 仅由诊断构建引用。保持原厂运动字段的 compute / onUpdate 调用顺序。
class ProbeApp extends FieldApp {
    function initialize() { FieldApp.initialize(); }
    function getInitialView() { return [new ProbeField()]; }
}

class ProbeField extends TrailField {
    function initialize() { TrailField.initialize(); }
    var seq = 0;
    var pending = false;
    var arrived = 0;
    var used = 0;
    var skipped = 0;
    var computes = 0;

    // 日志仅供独立诊断构建。序号对应这次 compute 正在处理的有效定位。
    function canVibrate() {
        var allowed = TrailField.canVibrate();
        System.println("HAPTIC59,"+(seq+1)+",allowed,"+(allowed ? 1 : 0));
        return allowed;
    }

    function pulse() {
        System.println("HAPTIC59,"+(seq+1)+",call,1");
        TrailField.pulse();
        System.println("HAPTIC59,"+(seq+1)+",returned,1");
    }

    function compute(info) {
        var start = System.getTimer();
        TrailField.compute(info);
        System.println("FIX19,"+start+","+info.currentLocationAccuracy+","+(info.currentLocation!=null ? 1 : 0)+","+(chart!=null && chart.fix!=null ? 1 : 0));
        if (chart!=null && chart.fix!=null) {
            if (pending) { skipped++; }
            arrived = start;
            computes = System.getTimer()-start;
            seq++;
            // 只记录导航页密度与匹配结果，避免输出绝对经纬度。
            var nav = chart.nav;
            System.println("NAV25,"+seq+","+nav.key+","+(nav.lines.size()/6)+","+
                (nav.progress==null ? -1 : Toybox.Math.round(nav.progress).toNumber())+","+
                (nav.uncertain ? 1 : 0)+","+(nav.off ? 1 : 0));
            System.println("STATE59,"+seq+","+start+","+info.timerState+","+
                (chart.waiting ? 1 : 0)+","+(chart.paused ? 1 : 0)+","+
                (nav.since==null ? -1 : nav.since)+","+(nav.off ? 1 : 0)+","+
                (nav.returned==null ? -1 : nav.returned));
            if (chart.paused) {
                // NAV25 仍是保留的匹配状态，暂停画面不会显示旧方向。
                System.println("HOLD35,"+seq+",PAUSED");
            } else if (nav.off) {
                // 不记录经纬度，只记录屏幕提示和对应的返回向量（分米）。
                var prompt=nav.label(start);
                var vector=nav.distance>=251 || nav.distance<=25 ? "-,-" :
                    Toybox.Math.round(nav.backX*10).toNumber()+","+Toybox.Math.round(nav.backY*10).toNumber();
                System.println("RET31,"+seq+","+prompt+","+vector);
            }
            pending = true;
        } else {
            pending = false;
        }
        used = System.getSystemStats().usedMemory;
    }

    function onUpdate(dc) {
        var before = chart==null ? 0 : chart.loads;
        var tick = System.getTimer();
        TrailField.onUpdate(dc);
        if (chart==null) { System.println("ERROR: MAP OFF"); return; }
        var end = System.getTimer();
        var stats = System.getSystemStats();
        var elapsed = pending && chart.fix!=null ? end-arrived : -1;
        pending=false;
        System.println("FR08,"+end+","+seq+","+elapsed+","+computes+","+(end-tick)+","+
            (chart.loads-before)+","+chart.cache.size()+","+used+","+stats.usedMemory+","+
            stats.freeMemory+","+stats.totalMemory+","+skipped+","+(chart.fix!=null ? 1 : 0));
    }
}
