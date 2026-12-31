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

    function compute(info) {
        var start = System.getTimer();
        TrailField.compute(info);
        System.println("FIX19,"+start+","+info.currentLocationAccuracy+","+(info.currentLocation!=null ? 1 : 0)+","+(chart!=null && chart.fix!=null ? 1 : 0));
        if (chart!=null && chart.fix!=null) {
            if (pending) { skipped++; }
            arrived = start;
            computes = System.getTimer()-start;
            seq++;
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
