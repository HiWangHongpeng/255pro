import Toybox.Test;
import Toybox.Position;
import Toybox.Graphics;

(:test)
function locationTest(logger) {
    var chart = new TrailMap();
    Test.assert(chart.fix == null);
    chart.locate(new Position.Location({
        :latitude => Offline.LAT, :longitude => Offline.LON, :format => :degrees
    }));
    var xy = chart.fix;
    Test.assert(xy != null && xy[0] > 127 && xy[0] < 129 && xy[1] > 127 && xy[1] < 129);
    chart.locate(null);
    Test.assert(chart.fix == null);
    return true;
}

(:test)
function renderTest(logger) {
    var chart = new TrailMap();
    Test.assert(chart.index.size()>0 && chart.cache.size()==0);
    var buffer = Graphics.createBufferedBitmap({:width => 260, :height => 260});
    var dc = buffer.get().getDc();
    chart.render(dc);
    chart.fix = [128, 128];
    chart.lastFix = Toybox.System.getTimer();
    chart.render(dc);
    chart.zoom = 4;
    chart.panX = 24;
    chart.panY = -24;
    chart.render(dc);
    chart.lastFix = Toybox.System.getTimer()-5001;
    chart.render(dc);
    Test.assert(chart.fix==null);
    chart.lastFix = Toybox.System.getTimer();
    chart.fix = [-300000, 128];
    chart.render(dc);
    return true;
}

(:test)
function replayTest(logger) {
    var target = new ReplayTarget();
    var size = ReplayData.count();
    var samples = [];
    var buffer = Graphics.createBufferedBitmap({:width => 260, :height => 260});
    var dc = buffer.get().getDc();
    var high = 0;
    var low = 0;
    var changed = 0;
    var prev = [0,0];
    var peak = 0;
    var maxSwap = 0;
    var durations = new [size*3];
    for (var pass=0; pass<3; pass++) {
        target.chart.mode = 0;
        target.chart.zoom = 1;
        for (var i=0; i<size; i++) {
            if (i%32==0) { samples = ReplayData.page(i); }
            var p = samples[i%32] as Toybox.Lang.Array;
            if (i == size/2) {
                target.step(null, -1);
                target.view.onUpdate(dc);
                Test.assert(target.chart.fix == null);
            }
            var tick = Toybox.System.getTimer();
            var before = target.chart.loads;
            target.step(new Position.Location({
                :longitude => p[0], :latitude => p[1], :format => :degrees
            }), i);
            var fix = target.chart.fix as Toybox.Lang.Array;
            Test.assert(fix != null && fix[0] >= p[2]-1 && fix[0] <= p[2]+1 &&
                        fix[1] >= p[3]-1 && fix[1] <= p[3]+1);
            if (i > 0 && (fix[0]!=prev[0] || fix[1]!=prev[1])) { changed++; }
            prev = fix;
            target.view.onUpdate(dc);
            var ms = Toybox.System.getTimer()-tick;
            durations[pass*size+i] = ms;
            if (target.chart.loads>before && ms>maxSwap) { maxSwap=ms; }
            var count = target.chart.cache.size();
            if (count>peak) { peak=count; }
            Test.assert(target.chart.covered(fix[0],fix[1]) && count>0 && count<=36);
            var stats = Toybox.System.getSystemStats();
            if (stats.usedMemory > high) { high = stats.usedMemory; }
            if (low==0 || stats.freeMemory < low) { low = stats.freeMemory; }
        }
        Toybox.System.println("pass="+pass+" used="+Toybox.System.getSystemStats().usedMemory+" loads="+target.chart.loads);
    }
    target.finish();
    durations.sort(null);
    var p95 = durations[(durations.size()*95+99)/100-1];
    Toybox.System.println("peakTiles="+peak+" swapMaxMs="+maxSwap+" p95Ms="+p95);
    Test.assert(p95<=2000);
    Toybox.System.println("frames="+durations.size()+" moves="+changed+" maxUsed="+high+" minFree="+low+" total="+Toybox.System.getSystemStats().totalMemory);
    Test.assert(changed>0 && high>0 && low>0);
    return true;
}
