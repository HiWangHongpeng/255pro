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
    Test.assert(chart.covered(Offline.START_X,Offline.START_Y) && chart.cache.size()==0);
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
    var samples = [] as Toybox.Lang.Array;
    var buffer = Graphics.createBufferedBitmap({:width => 260, :height => 260});
    var dc = buffer.get().getDc();
    var high = 0;
    var low = 0;
    var changed = 0;
    var prev = [0,0];
    var peak = 0;
    var maxSwap = 0;
    var maxError = 0;
    var unknown = 0;
    var durations = new [size*3];
    for (var pass=0; pass<3; pass++) {
        target.chart.mode = 0;
        target.chart.nav = new Navigation();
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
            var nav = target.chart.nav;
            Test.assert(nav.distance<=2 && !nav.off);
            if (nav.uncertain) { unknown++; }
            else {
                var err = (nav.progress-p[4]).abs();
                if (err>maxError) { maxError=err; }
            }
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
    Toybox.System.println("maxProgressError="+maxError+" uncertain="+unknown);
    Test.assert(maxError<=25 && unknown<=size*3/100);
    durations.sort(null);
    var p95 = durations[(durations.size()*95+99)/100-1];
    Toybox.System.println("peakTiles="+peak+" swapMaxMs="+maxSwap+" p95Ms="+p95);
    Test.assert(p95<=2000);
    Toybox.System.println("frames="+durations.size()+" moves="+changed+" maxUsed="+high+" minFree="+low+" total="+Toybox.System.getSystemStats().totalMemory);
    Test.assert(changed>0 && high>0 && low>0);
    return true;
}

(:test)
function navigationTest(logger) {
    var nav = new Navigation();
    nav.lines=[0,0,200,0,0,200];
    nav.matchPoint(10.0,50.0,0);
    Test.assert(nav.since==null && !nav.off);
    for (var j=0; j<10; j++) {
        var base=1000+j*30000;
        for (var s=0; s<=15; s++) {
            nav.matchPoint(10.0,51.0,base+s*1000);
            Test.assert(nav.off==(s==15));
        }
        Test.assertEqual("OFF 51m N",nav.label(base+15000));
        nav.matchPoint(10.0,26.0,base+16000);
        Test.assert(nav.since==null && nav.off);
        for (var k=0; k<=10; k++) {
            nav.matchPoint(10.0,25.0,base+17000+k*1000);
            Test.assert(nav.off==(k<10));
        }
        Test.assertEqual("ON ROUTE",nav.label(base+27000));
    }
    nav.matchPoint(20.0,80.0,301000);
    nav.missing();
    nav.matchPoint(20.0,80.0,320000);
    Test.assert(!nav.off && nav.since==320000);
    nav.matchPoint(20.0,0.0,321000);
    Test.assertEqual("GPS OK",nav.label(321000));
    nav.lines=[0,0,200,0,0,200,200,0,-200,0,1000,200];
    nav.matchPoint(50.0,0.0,322000);
    Test.assert(!nav.uncertain && nav.progress==50);
    nav.matchPoint(50.0,0.0,400000);
    Test.assert(nav.uncertain);
    // 确实沿原路后退 80 米，跨过两段接缝，不能锁死在最高进度。
    var reverse = new Navigation();
    reverse.lines=[0,0,30,0,0,30,30,0,30,0,30,30,60,0,30,0,60,30];
    for (var n=0; n<=80; n++) {
        reverse.matchPoint(85.0-n,0.0,n*1000);
        Test.assert(!reverse.uncertain && (reverse.progress-(85-n)).abs()<=12);
    }
    Test.assert(reverse.progress==5);
    reverse.missing();
    Test.assert(reverse.recentPeak==null);
    return true;
}

(:test)
function climbTest(logger) {
    var plan = new ClimbPlan();
    var prior = Offline.ASCENT;
    for (var i=0; i<=Offline.STEPS; i++) {
        plan.update(i.toFloat()/Offline.STEPS*Offline.LENGTH);
        Test.assert(plan.remaining<=prior && plan.remaining>=0);
        if (i==0) { Test.assertEqual(Offline.ASCENT,plan.remaining); }
        prior=plan.remaining;
    }
    Test.assertEqual(0,prior);
    var buffer = Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    for (var j=0; j<plan.hills.size(); j+=5) {
        plan.update(plan.hills[j]);
        Test.assertEqual(j,plan.active);
        for (var k=0; k<4; k++) { plan.draw(dc,k); }
        plan.update(plan.hills[j+1]);
        Test.assert(plan.active!=j);
    }
    if (Offline.LOW_RELIEF) {
        plan.update(0);
        for (var phase=0; phase<4; phase++) {
            Test.assertEqual("LOW RELIEF",plan.line(phase));
            plan.draw(dc,phase);
        }
    }
    Toybox.System.println("climbs="+(plan.hills.size()/5)+" ascent="+Offline.ASCENT);
    return true;
}

(:test)
function staleFixTest(logger) {
    var target = new ReplayTarget();
    var chart = target.chart;
    var buffer = Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    var mid = ReplayData.count()/2;
    var data = ReplayData.page(mid-mid%32) as Toybox.Lang.Array;
    var point = data[mid%32] as Toybox.Lang.Array;
    var loc = new Position.Location({:latitude=>point[1],:longitude=>point[0],:format=>:degrees});
    var first = (ReplayData.page(0) as Toybox.Lang.Array)[0] as Toybox.Lang.Array;
    var start = new Position.Location({:latitude=>first[1],:longitude=>first[0],:format=>:degrees});
    target.inject(start,Position.QUALITY_LAST_KNOWN);
    Test.assert(chart.fix==null && chart.nav.progress==null);
    for (var zoom=1; zoom<=4; zoom*=2) {
        chart.zoom=zoom;
        target.inject(loc,Position.QUALITY_GOOD);
        target.view.onUpdate(dc);
        var x=chart.centerX;
        var y=chart.centerY;
        var loads=chart.loads;
        Test.assert((x-point[2]).abs()<1 && (y-point[3]).abs()<1);
        var stamp=chart.lastFix;
        Test.assert(!chart.expire(stamp+4999) && chart.fix!=null);
        Test.assert(chart.expire(stamp+5000) && chart.fix==null && chart.nav.lost);
        Test.assert(!chart.expire(stamp+6000));
        target.view.onUpdate(dc);
        Test.assert(chart.centerX==x && chart.centerY==y && loads==chart.loads);
        target.inject(start,Position.QUALITY_LAST_KNOWN);
        target.inject(start,Position.QUALITY_NOT_AVAILABLE);
        target.view.onUpdate(dc);
        Test.assert(chart.fix==null && chart.lastFix==stamp && chart.nav.since==null);
        Test.assert(chart.centerX==x && chart.centerY==y);
        target.inject(start,Position.QUALITY_USABLE);
        target.view.onUpdate(dc);
        Test.assert(chart.fix!=null && !chart.nav.lost);
        Test.assert((chart.centerX-first[2]).abs()<1 && (chart.centerY-first[3]).abs()<1);
        Test.assertEqual("GPS OK",chart.nav.label(chart.lastFix));
        target.inject(null,Position.QUALITY_GOOD);
        Test.assert(chart.fix==null);
        target.inject(loc,Position.QUALITY_POOR);
        Test.assert(chart.fix!=null);
        target.inject(loc,null);
        Test.assert(chart.fix!=null);
        target.inject(null,null);
    }
    target.finish();
    return true;
}

(:test)
class CoverageMap extends TrailMap {
    var gaps = 0;
    var failAt = null;
    var attempts = 0;

    function initialize() { TrailMap.initialize(); }
    function loadTile(resource) {
        attempts++;
        if (attempts==failAt) { return null; }
        return TrailMap.loadTile(resource);
    }
    function drawGap(dc,x,y,size) {
        gaps++;
        TrailMap.drawGap(dc,x,y,size);
    }
}

(:test)
function coverageTest(logger) {
    var chart = new CoverageMap();
    var buffer = Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    for (var z=1; z<=4; z*=2) {
        chart.zoom=z;
        chart.panX=0;
        chart.panY=0;
        chart.gaps=0;
        chart.render(dc);
        var area=(chart.right-chart.left+1)*(chart.bottom-chart.top+1);
        Test.assert(chart.cache.size()>0 && chart.cache.size()+chart.gaps==area);
        var before=chart.loads;
        chart.render(dc);
        Test.assertEqual(before,chart.loads);
        // 列号增加 10000、行号减少 1 在未检查边界时会误命中原地图。
        chart.panX=640000;
        chart.panY=-64;
        chart.gaps=0;
        chart.render(dc);
        area=(chart.right-chart.left+1)*(chart.bottom-chart.top+1);
        Test.assertEqual(0,chart.cache.size());
        Test.assertEqual(area,chart.gaps);
        Test.assertEqual(before,chart.loads);
        chart.panX=0;
        chart.panY=0;
        chart.render(dc);
        Test.assert(chart.cache.size()>0 && chart.loads>before);
    }
    return true;
}
