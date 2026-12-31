import Toybox.Test;
import Toybox.Math;
import Toybox.System;

// 独立的香港路线测试，不进入普通构建。时间由测试传入。
(:test)
function detoursTest(logger) {
    var sites = TrialSites.points() as Toybox.Lang.Array;
    Test.assertEqual(10,sites.size());
    for (var i=0; i<sites.size(); i++) {
        var p = sites[i] as Toybox.Lang.Array;
        var nav = new Navigation();
        for (var t=0; t<=75; t++) {
            var meters = t<24 ? 3*t : (t<=44 ? 72 : (t<68 ? 3*(68-t) : 0));
            nav.update(p[2]+p[4]*meters,p[3]+p[5]*meters,t*1000);
            Test.assert((nav.distance-meters).abs()<1);
            Test.assert(nav.off==(t>=32 && t<70));
            if (t==32) {
                Test.assert(nav.label(t*1000).find("OFF ")==0);
                // 返回向量应当指向原始起测线段，允许米制端点取整。
                Test.assert((nav.backX+p[4]*72).abs()<2 && (nav.backY+p[5]*72).abs()<2);
            }
            if (t==70) { Test.assertEqual("ON ROUTE",nav.label(t*1000)); }
        }
        Test.assert(!nav.uncertain && (nav.progress-p[1]).abs()<2);
        // 14 秒超界后失锁，先前的累计时间不能带入恢复后的提醒。
        var x = p[2]+p[4]*72;
        var y = p[3]+p[5]*72;
        for (var j=76; j<=90; j++) { nav.update(x,y,j*1000); }
        Test.assert(!nav.off);
        nav.missing();
        Test.assert(!nav.off && nav.since==null);
        for (var s=96; s<=111; s++) {
            nav.update(x,y,s*1000);
            Test.assert(nav.off==(s==111));
        }
        // 已确认偏航后，短暂返回再失锁也不能提前解除。
        for (var u=112; u<=121; u++) { nav.update(p[2],p[3],u*1000); }
        Test.assert(nav.off);
        for (var v=127; v<=137; v++) {
            nav.update(p[2],p[3],v*1000);
            Test.assert(nav.off==(v<137));
        }
        System.println("DETOUR segment="+p[0]+" out=15 back=10 loss=ok");
    }
    return true;
}

(:test)
function courseClockTest(logger) {
    var nav = new Navigation();
    var page = ReplayData.page(0) as Toybox.Lang.Array;
    var a = page[0] as Toybox.Lang.Array;
    var b = page[1] as Toybox.Lang.Array;
    var idx = 1;
    var maxError = 0;
    var maxDistance = 0;
    var uncertain = 0;
    var falseAlarms = 0;
    var jumps = 0;
    var lastKey = null;
    var changes = 0;
    for (var t=0; t<=36000; t++) {
        var at = t/36000.0*Offline.LENGTH;
        while (b[4]<at && idx+1<ReplayData.count()) {
            a=b;
            idx++;
            if (idx%32==0) { page=ReplayData.page(idx); }
            b=page[idx%32] as Toybox.Lang.Array;
        }
        var fraction = b[4]>a[4] ? (at-a[4])/(b[4]-a[4]) : 0.0;
        var x = ((a[0]-Offline.LON+(b[0]-a[0])*fraction)*Offline.SX*Offline.MPP).toFloat();
        var y = ((Offline.LAT-a[1]+(a[1]-b[1])*fraction)*Offline.SY*Offline.MPP).toFloat();
        var before = nav.off;
        nav.update(x+6*Math.sin(t*.17),y+6*Math.cos(t*.23),t*1000);
        if (nav.key!=lastKey) { lastKey=nav.key; changes++; }
        if (!before && nav.off) { falseAlarms++; }
        if (nav.distance>maxDistance) { maxDistance=nav.distance; }
        if (nav.uncertain || nav.progress==null) {
            uncertain++;
        } else {
            var err=(nav.progress-at).abs();
            if (err>maxError) { maxError=err; }
            if (err>150) {
                if (jumps==0) { System.println("BRANCH sec="+t+" at="+at+" selected="+nav.progress); }
                jumps++;
            }
        }
    }
    System.println("CLOCK fixes=36001 pages="+changes+" alarms="+falseAlarms+" ambiguous="+uncertain+" jumps="+jumps+" maxError="+maxError+" maxDistance="+maxDistance);
    Test.assert(falseAlarms==0 && jumps==0 && maxError<50 && maxDistance<10 && uncertain<360);
    return true;
}
