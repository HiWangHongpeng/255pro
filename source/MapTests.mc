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
    chart.focusX = chart.centerX+24;
    chart.focusY = chart.centerY-24;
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
    var arrows = 0;
    var durations = new [size*3];
    for (var pass=0; pass<3; pass++) {
        target.chart.mode = 0;
        target.chart.nav = new Navigation();
        target.chart.zoom = 1;
        for (var i=0; i<size; i++) {
            if (i%32==0) { samples = ReplayData.page(i) as Toybox.Lang.Array; }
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
            var arrow = nav.ahead(Offline.MPP.toFloat()) as Toybox.Lang.Array or Null;
            if (arrow!=null) {
                arrows++;
                Test.assert(!nav.uncertain && !nav.off && arrow[0].abs()<=24 && arrow[1].abs()<=24);
            }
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
    Toybox.System.println("aheadCandidates="+arrows);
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
    // 已确认偏航时，九秒正确返回后的一次错误路段必须中断计时。
    var detour = new Navigation();
    detour.lines=[0,0,200,0,0,200,0,40,200,0,5000,200];
    detour.matchPoint(100.0,0.0,0);
    for (var i=1; i<=16; i++) {
        detour.matchPoint(100.0,-60.0,i*1000);
    }
    Test.assert(detour.off);
    for (var p=17; p<=26; p++) {
        detour.matchPoint(100.0,0.0,p*1000);
    }
    Test.assert(detour.off && detour.since==17000);
    detour.matchPoint(100.0,40.0,27000);
    Test.assert(detour.off && detour.uncertain && detour.since==null);
    Test.assertEqual("ROUTE ?",detour.label(27000));
    for (var q=28; q<=38; q++) {
        detour.matchPoint(100.0,0.0,q*1000);
        Test.assert(detour.off==(q<38));
    }
    Test.assertEqual("ON ROUTE",detour.label(38000));
    detour.matchPoint(100.0,-26.0,39000);
    Test.assert(detour.returned==null && !detour.off);
    detour.matchPoint(100.0,0.0,40000);
    Test.assert(!detour.label(40000).equals("ON ROUTE"));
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
        // 静止时只要再次收到合格位置，就不能借旧时刻使新坐标过期。
        chart.lastFix -= 6000;
        target.inject(loc,Position.QUALITY_POOR);
        Test.assert(!chart.stale && !chart.expire(Toybox.System.getTimer()));
        var stamp=chart.lastFix;
        Test.assert(!chart.expire(stamp+4999) && chart.fix!=null);
        Test.assert(chart.expire(stamp+5000) && chart.fix==null && chart.nav.lost);
        Test.assert(!chart.expire(stamp+6000) && chart.stale);
        target.view.onUpdate(dc);
        Test.assert(chart.centerX==x && chart.centerY==y && loads==chart.loads);
        target.inject(start,Position.QUALITY_LAST_KNOWN);
        target.inject(start,Position.QUALITY_NOT_AVAILABLE);
        target.view.onUpdate(dc);
        Test.assert(chart.fix==null && chart.lastFix==stamp && !chart.stale && chart.nav.since==null);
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
        chart.focusX=null;
        chart.focusY=null;
        chart.gaps=0;
        chart.render(dc);
        var area=(chart.right-chart.left+1)*(chart.bottom-chart.top+1);
        Test.assert(chart.cache.size()>0 && chart.cache.size()+chart.gaps==area);
        var before=chart.loads;
        chart.render(dc);
        Test.assertEqual(before,chart.loads);
        // 列号增加 10000、行号减少 1 在未检查边界时会误命中原地图。
        chart.focusX=chart.centerX+640000;
        chart.focusY=chart.centerY-64;
        chart.gaps=0;
        chart.render(dc);
        area=(chart.right-chart.left+1)*(chart.bottom-chart.top+1);
        Test.assertEqual(0,chart.cache.size());
        Test.assertEqual(area,chart.gaps);
        Test.assertEqual(before,chart.loads);
        chart.focusX=null;
        chart.focusY=null;
        chart.render(dc);
        Test.assert(chart.cache.size()>0 && chart.loads>before);
    }
    return true;
}

// 同一路面对应相隔约四公里的去程和回程。先有一次可靠定位，再模拟中断。
(:test)
function branchHistoryTest(logger) {
    // 停在相邻支路不应仅因过了一分钟而跳到五公里之外。
    var spike=new Navigation();
    spike.lines=[0,0,200,0,0,200,0,40,200,0,5000,200];
    spike.matchPoint(100.0,0.0,0);
    for (var sec=1; sec<60; sec++) {
        spike.matchPoint(100.0,40.0,sec*1000);
        Test.assert(spike.uncertain && spike.progress==100 && spike.matched==0);
        Test.assert(spike.distance==0 && !spike.off);
        Test.assertEqual("ROUTE ?",spike.label(sec*1000));
    }
    for (var hold=60; hold<=310; hold++) {
        spike.matchPoint(100.0,40.0,hold*1000);
        Test.assert(spike.uncertain && spike.progress==100 && spike.matched==0);
    }
    // 到达可能的里程时允许重定位。5000 米差值，直距 40 米，额外余量 30 米。
    spike.matchPoint(100.0,40.0,821000);
    Test.assert(spike.uncertain);
    spike.matchPoint(100.0,40.0,822000);
    Test.assert(!spike.uncertain && spike.progress==5100);
    // 一分钟后刚越过 80 米不能直接切换。沿新支路连续前进后才确认抄近路。
    var shortcut=new Navigation();
    shortcut.lines=[0,0,200,0,0,200,0,80,200,0,5000,200];
    shortcut.matchPoint(100.0,0.0,0);
    shortcut.matchPoint(100.0,80.0,60000);
    Test.assert(shortcut.uncertain && shortcut.progress==100);
    for (var step=0; step<10; step++) {
        shortcut.matchPoint(100.0+step*2,81.0,61000+step*1000);
        Test.assert(shortcut.uncertain && shortcut.progress==100 && shortcut.matched==0);
    }
    shortcut.matchPoint(120.0,81.0,71000);
    Test.assert(!shortcut.uncertain && shortcut.progress==5120 && shortcut.trial==null);
    // 远处错误路段上的十米往复和失锁不能让原进度跳到终点附近。
    var far=new Navigation();
    far.lines=[0,0,200,0,0,200,0,120,200,0,5000,200];
    far.matchPoint(100.0,0.0,0);
    for (var sec2=1; sec2<=16; sec2++) {
        far.matchPoint(100.0,-60.0,sec2*1000);
    }
    for (var k2=60; k2<=170; k2++) {
        far.matchPoint(100.0+k2%11,120.0,k2*1000);
        Test.assert(far.uncertain && far.progress==100 && far.since==null && far.off);
    }
    far.missing();
    for (var move=0; move<=8; move++) {
        far.matchPoint(100.0+2*move,120.0,180000+move*1000);
    }
    far.matchPoint(121.0,120.0,193000);
    Test.assert(far.uncertain && far.progress==100 && far.off);
    far.matchPoint(125.0,131.0,194000);
    Test.assert(far.trial==null && far.off);
    for (var back=0; back<=10; back++) {
        far.matchPoint(100.0+back,0.0,195000+back*1000);
        Test.assert(far.off==(back<10));
    }
    Test.assertEqual("ON ROUTE",far.label(205000));
    Test.assert(!far.uncertain && far.progress==110);
    // 里程与坐标位移一致时，稀疏定位的大步进和沿原路返回均可确认。
    var straight=new Navigation();
    straight.lines=[0,0,300,0,0,300];
    straight.matchPoint(0.0,0.0,0);
    straight.matchPoint(250.0,0.0,1000);
    Test.assert(!straight.uncertain && straight.progress==250);
    straight.matchPoint(0.0,0.0,2000);
    Test.assert(!straight.uncertain && straight.progress==0);
    for (var reverse=0; reverse<2; reverse++) {
        var nav=new Navigation();
        nav.lines=reverse==0 ? [0,0,200,0,1000,200] : [200,0,-200,0,5000,200];
        nav.matchPoint(100.0,0.0,0);
        var prior=nav.progress;
        nav.lines=[0,0,200,0,1000,200,200,0,-200,0,5000,200];
        var dir=reverse==0 ? 1 : -1;
        for (var n=0; n<=12; n++) {
            nav.matchPoint(100.0+dir*n*2,0.0,60000+n*1000);
            if (n<10) {
                Test.assert(nav.uncertain && nav.progress==prior);
            } else {
                Test.assert(!nav.uncertain && (nav.progress-prior-n*2).abs()<0.1);
            }
        }
    }

    var testNav=new Navigation();
    testNav.lines=[0,0,200,0,1000,200];
    testNav.matchPoint(100.0,0.0,0);
    testNav.lines=[0,0,200,0,1000,200,200,0,-200,0,5000,200];
    for (var t=0; t<12; t++) {
        testNav.matchPoint(100.0+t%3,0.0,70000+t*1000);
        Test.assert(testNav.uncertain);
    }
    // 静止后的单次漂移、原路后退都没有持续前进的证据。
    testNav.matchPoint(130.0,0.0,82000);
    Test.assert(testNav.uncertain);
    for (var u=1; u<=12; u++) {
        testNav.matchPoint(130.0-3*u,0.0,82000+u*1000);
        Test.assert(testNav.uncertain);
    }
    testNav.missing();
    Test.assert(testNav.trial==null);
    for (var s=0; s<=8; s++) {
        testNav.matchPoint(100.0+s*2,0.0,100000+s*1000);
    }
    // 前后两段 16 米之间失锁 5 秒，不能拼起来通过。
    for (var k=0; k<=8; k++) {
        testNav.matchPoint(116.0+k*2,0.0,113000+k*1000);
        Test.assert(testNav.uncertain);
    }
    // 同样的移动，若两条分支都在可能里程范围内，或旧记录已超过五分钟，保持未知。
    testNav.lines=[0,0,200,0,1000,200,200,0,-200,0,1300,200];
    for (var j=0; j<=12; j++) {
        testNav.matchPoint(100.0+j*2,0.0,130000+j*1000);
        Test.assert(testNav.uncertain);
    }
    testNav.lines=[0,0,200,0,1000,200,200,0,-200,0,5000,200];
    for (var q=0; q<=12; q++) {
        testNav.matchPoint(100.0+q*2,0.0,301000+q*1000);
        Test.assert(testNav.uncertain);
    }
    return true;
}

(:test)
function aheadTest(logger) {
    var nav=new Navigation();
    Test.assert(nav.ahead(4.0)==null);
    nav.lines=[0,0,40,0,0,40, 40,0,160,0,40,160, 200,0,-200,0,1000,200];
    nav.progress=10.0;
    nav.previousX=10.0;
    nav.previousY=0.0;
    nav.uncertain=false;
    // 同一地理位置的去程、返程，倍率改变后屏幕距离不变。
    for (var zoom=1; zoom<=4; zoom*=2) {
        var east=nav.ahead(4.0/zoom);
        Test.assert(east!=null && (east[0]-18).abs()<0.01 && east[1]==0 && east[2]>5.9);
    }
    nav.progress=1190.0;
    nav.previousX=10.0;
    Test.assert(nav.ahead(4.0)==null); // 终点前不够 72 米
    nav.progress=1100.0;
    nav.previousX=100.0;
    var west=nav.ahead(4.0);
    Test.assert(west!=null && west[0]<-17.9 && west[2]<-5.9);
    nav.off=true;
    Test.assert(nav.ahead(4.0)==null);
    nav.off=false;
    nav.uncertain=true;
    Test.assert(nav.ahead(4.0)==null);
    nav.uncertain=false;
    // 不跨页内空档外推，不除以零，也不把回头弯的标记压在定位点上。
    Test.assert(nav.pointAt(220.0)==null && nav.pointAt(-1.0)==null);
    nav.lines=[0,0,1,0,0,0];
    Test.assert(nav.pointAt(0.0)==null);
    nav.progress=0.0;
    nav.previousX=0.0;
    nav.lines=[0,0,38,0,0,38, 38,0,-38,0,38,38];
    Test.assert(nav.ahead(4.0)==null);
    nav.lines=[0,0,0,-72,0,72];
    var north=nav.ahead(4.0);
    Test.assert(north!=null && north[0]==0 && north[1]==-18 && north[3]<-5.9);
    nav.missing();
    Test.assert(nav.ahead(4.0)==null);
    return true;
}

// 进度接近末点但直线距离过远时，不能把投影当成到达。
(:test)
function finishTest(logger) {
    var chart=new TrailMap();
    var nav=chart.nav;
    var buffer=Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc=buffer.get().getDc();
    nav.previousX=Offline.END_X.toFloat();
    nav.previousY=Offline.END_Y.toFloat();
    nav.progress=0.0;
    nav.uncertain=false;
    Test.assert(!nav.finalLeg() && !nav.label(0).equals("NEAR END"));
    nav.progress=Offline.LENGTH-42.0;
    Test.assert(nav.label(0).find(" 50m")!=null);
    nav.progress=Offline.LENGTH-20.0;
    nav.previousX=Offline.END_X+20.0;
    Test.assertEqual("NEAR END",nav.label(0));
    for (var scale=1; scale<=4; scale*=2) {
        Test.assert(chart.drawFinish(dc,260,260,4.0/scale));
    }
    nav.previousX=Offline.END_X+20.1;
    Test.assertEqual("END ?",nav.label(0));
    nav.previousX=Offline.END_X-120.0;
    Test.assert(!chart.drawFinish(dc,260,260,1.0));
    nav.progress=Offline.LENGTH.toFloat();
    nav.previousX=Offline.END_X.toFloat();
    nav.off=true;
    nav.distance=0.0;
    Test.assert(!nav.finalLeg() && !nav.label(0).equals("NEAR END"));
    nav.off=false;
    nav.recovered=1000;
    Test.assertEqual("GPS OK",nav.label(3000));
    Test.assertEqual("NEAR END",nav.label(4000));
    chart.setPaused(true);
    Test.assert(!nav.finalLeg() && !chart.drawFinish(dc,260,260,4.0));
    return true;
}
