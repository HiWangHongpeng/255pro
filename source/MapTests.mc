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
    Test.assertEqual(16, chart.tiles.size());
    var buffer = Graphics.createBufferedBitmap({:width => 260, :height => 260});
    var dc = buffer.get().getDc();
    chart.render(dc);
    chart.fix = [128, 128];
    chart.render(dc);
    chart.zoom = 4;
    chart.panX = 24;
    chart.panY = -24;
    chart.render(dc);
    chart.fix = [-1, 128];
    chart.render(dc);
    return true;
}

(:test)
function replayTest(logger) {
    var target = new ReplayTarget();
    var samples = ReplayData.points() as Toybox.Lang.Array;
    var buffer = Graphics.createBufferedBitmap({:width => 260, :height => 260});
    var dc = buffer.get().getDc();
    var high = 0;
    var low = 0;
    var changed = 0;
    var prev = [0,0];
    for (var i=0; i<samples.size(); i++) {
        var p = samples[i] as Toybox.Lang.Array;
        if (i == samples.size()/2) {
            target.step(null, -1);
            target.view.onUpdate(dc);
            Test.assert(target.chart.fix == null);
        }
        target.step(new Position.Location({
            :longitude => p[0], :latitude => p[1], :format => :degrees
        }), i);
        var fix = target.chart.fix as Toybox.Lang.Array;
        Test.assert(fix != null && fix[0] >= p[2]-1 && fix[0] <= p[2]+1 &&
                    fix[1] >= p[3]-1 && fix[1] <= p[3]+1);
        if (i > 0 && (fix[0]!=prev[0] || fix[1]!=prev[1])) { changed++; }
        prev = fix;
        target.view.onUpdate(dc);
        var stats = Toybox.System.getSystemStats();
        if (stats.usedMemory > high) { high = stats.usedMemory; }
        if (i==0 || stats.freeMemory < low) { low = stats.freeMemory; }
    }
    target.finish();
    Toybox.System.println("frames="+samples.size()+" moves="+changed+" maxUsed="+high+" minFree="+low+" total="+Toybox.System.getSystemStats().totalMemory);
    Test.assert(changed>0 && high>0 && low>0);
    return true;
}
