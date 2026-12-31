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

// 香港路线以恒定速度回放，50 秒实际前进约 71.82 米。将 1× 箭尖在地图中的
// 米制坐标保存 50 步，再与此刻无噪声的 GPX 插值对比。只在测试版记录。
(:test)
class AheadReference {
    var queue as Toybox.Lang.Array = new [50];
    var compared = 0;
    var over10 = 0;
    var worst = 0.0;

    function sample(nav as Navigation,t,x,y) {
        var slot=t%50;
        var prev=queue[slot] as Toybox.Lang.Array or Null;
        if (prev!=null) {
            var dx=prev[0]-x;
            var dy=prev[1]-y;
            var error=Math.sqrt(dx*dx+dy*dy);
            if (error>worst) { worst=error; }
            if (error>10) { over10++; }
            compared++;
        }
        var arrow=nav.ahead(4.0);
        queue[slot]=arrow==null ? null : [nav.previousX+arrow[0]*4,nav.previousY+arrow[1]*4];
    }
}

(:test)
function courseClockTest(logger) {
    var reference=new AheadReference();
    var nav = new Navigation();
    var page = ReplayData.page(0) as Toybox.Lang.Array;
    var a = page[0] as Toybox.Lang.Array;
    var b = page[1] as Toybox.Lang.Array;
    var idx = 1;
    var maxError = 0;
    var maxDistance = 0;
    var nearCount = 0;
    var firstNear = null;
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
            if (idx%32==0) { page=ReplayData.page(idx) as Toybox.Lang.Array; }
            b=page[idx%32] as Toybox.Lang.Array;
        }
        var fraction = b[4]>a[4] ? (at-a[4])/(b[4]-a[4]) : 0.0;
        var x = ((a[0]-Offline.LON+(b[0]-a[0])*fraction)*Offline.SX*Offline.MPP).toFloat();
        var y = ((Offline.LAT-a[1]+(a[1]-b[1])*fraction)*Offline.SY*Offline.MPP).toFloat();
        var before = nav.off;
        nav.update(x+6*Math.sin(t*.17),y+6*Math.cos(t*.23),t*1000);
        reference.sample(nav,t,x,y);
        if (nav.finalLeg() && nav.label(t*1000).equals("NEAR END")) {
            if (firstNear==null) { firstNear=t; }
            nearCount++;
            Test.assert(Offline.LENGTH-at<=32);
        }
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
    System.println("FINISH first="+firstNear+" count="+nearCount+" label="+nav.label(36000000));
    Test.assert(nearCount>0 && nav.label(36000000).equals("NEAR END"));
    System.println("AHEAD compared="+reference.compared+" over10="+reference.over10+" worst="+reference.worst);
    Test.assert(reference.compared>0 && reference.worst<52);
    System.println("CLOCK fixes=36001 pages="+changes+" alarms="+falseAlarms+" ambiguous="+uncertain+" jumps="+jumps+" maxError="+maxError+" maxDistance="+maxDistance);
    Test.assert(falseAlarms==0 && jumps==0 && maxError<50 && maxDistance<10 && uncertain<360);
    return true;
}

// 参考值来自 Python 对整条未取整 GPX 的投影，不用导航索引构造预期距离。
(:test)
function returnRangeTest(logger) {
    var sites = TrialSites.points() as Toybox.Lang.Array;
    var offsets = TrialSites.offsets() as Toybox.Lang.Array;
    var expected = TrialSites.distances() as Toybox.Lang.Array;
    var shown=0;
    var beyond=0;
    var empty=0;
    var switched=0;
    var maxError=0.0;
    for (var i=0; i<sites.size(); i++) {
        var p=sites[i] as Toybox.Lang.Array;
        var row=expected[i] as Toybox.Lang.Array;
        var nav=new Navigation();
        nav.update(p[2],p[3],0);
        var progress=nav.progress;
        for (var sec=1; sec<=16; sec++) {
            nav.update(p[2]+p[4]*72,p[3]+p[5]*72,sec*1000);
        }
        Test.assert(nav.off);
        for (var j=0; j<offsets.size(); j++) {
            var at=17000+j*1000;
            var d=offsets[j];
            var x=p[2]+p[4]*d;
            var y=p[3]+p[5]*d;
            nav.update(x,y,at);
            Test.assert(nav.off && nav.uncertain && nav.progress==progress);
            Test.assert(nav.key==Math.floor(y/256.0).toNumber()*10000+Math.floor(x/256.0).toNumber());
            if (row[j]>251) {
                Test.assertEqual("OFF ROUTE",nav.label(at));
                beyond++;
                continue;
            }
            var err=(row[j]-nav.distance).abs();
            if (err>maxError) { maxError=err; }
            Test.assert(err<1 && nav.label(at)!="OFF ROUTE");
            if (nav.lines.size()==0) { empty++; }
            if ((row[j]-d).abs()<0.01) {
                Test.assert(-(p[4]*nav.backX+p[5]*nav.backY)>nav.distance*0.995);
            } else {
                switched++;
            }
            shown++;
        }
        for (var k=0; k<=10; k++) {
            nav.update(p[2],p[3],30000+k*1000);
            Test.assert(nav.off==(k<10));
        }
        Test.assertEqual("ON ROUTE",nav.label(40000));
    }
    System.println("RETURN shown="+shown+" beyond="+beyond+" empty="+empty+" closer="+switched+" maxError="+maxError);
    Test.assert(shown+beyond==100 && empty>0 && switched>0 && beyond>0);
    return true;
}

// 香港样本的起点和终点相隔约 2 米。向西离图后，沿去程首段重新出发。
(:test)
function loopRejoinTest(logger) {
    var first=ReplayData.page(0) as Toybox.Lang.Array;
    var start=first[0] as Toybox.Lang.Array;
    var x=((start[0]-Offline.LON)*Offline.SX*Offline.MPP).toFloat();
    var y=((Offline.LAT-start[1])*Offline.SY*Offline.MPP).toFloat();
    var nav=new Navigation();
    for (var t=0; t<=90; t++) {
        var m=t<=45 ? t*8 : (90-t)*8;
        nav.update(x-m,y,t*1000);
        Test.assert(nav.off==(t>=22));
        Test.assert(nav.progress!=null && nav.progress<5);
    }
    var confirmed=null;
    for (var i=1; i<=30; i++) {
        // 首段走向由原始 GPX 前两点确定，使用固定的米制位移兼容密集插值测试。
        var d=i*3.679;
        nav.update(x+0.718*d,y-0.696*d,90000+i*1000);
        Test.assert(nav.off==(i<7));
        if (!nav.uncertain) {
            if (confirmed==null) { confirmed=i; }
            Test.assert((nav.progress-d).abs()<2);
        }
        if (i==8) { Test.assertEqual("ON ROUTE",nav.label(98000)); }
    }
    Test.assert(confirmed!=null && confirmed<=10 && !nav.uncertain);
    Test.assert(nav.label(120000).find("0% ")==0);
    System.println("REJOIN first="+confirmed+" progress="+nav.progress+" label="+nav.label(120000));
    return true;
}

// 误定位 1 秒落在同一 GPX 的遥远里程上，下一秒回到正常路线。
(:test)
function branchSpikeTest(logger) {
    var cases=TrialSites.jumps() as Toybox.Lang.Array;
    var wrong=0;
    var held=0;
    var returned=0;
    for (var i=0; i<cases.size(); i++) {
        var p=cases[i] as Toybox.Lang.Array;
        var nav=new Navigation();
        nav.update(p[2],p[3],0);
        Test.assert(!nav.uncertain && (nav.progress-p[0]).abs()<=2);
        var start=nav.progress;
        nav.update(p[4],p[5],1000);
        var after=nav.progress;
        if (!nav.uncertain && (after-p[0]).abs()>150) { wrong++; }
        if (nav.uncertain && start==after && nav.matched==0) { held++; }
        var suppressed=nav.uncertain;
        nav.update(p[6],p[7],2000);
        if (!nav.uncertain && (nav.progress-p[0]-2).abs()<=2) { returned++; }
        System.println("SPIKE start="+p[0]+" other="+p[1]+" selected="+after+" hidden="+suppressed+" next="+nav.progress+" uncertain="+nav.uncertain);
        Test.assert(!nav.off);
    }
    System.println("SPIKE total="+cases.size()+" wrong="+wrong+" held="+held+" recovered="+returned);
    Test.assert(cases.size()==4 && wrong==0 && held==4 && returned==4);
    return true;
}

// 连续 5 分钟位于靠近另一段路线的错误坐标。失锁后的首次恢复定位不应改写圈次。
(:test)
function sustainedDriftTest(logger) {
    var cases=TrialSites.jumps() as Toybox.Lang.Array;
    var wrong=0;
    var guarded=0;
    var recovered=0;
    for (var i=0; i<cases.size(); i++) {
        var p=cases[i] as Toybox.Lang.Array;
        var nav=new Navigation();
        nav.update(p[2],p[3],0);
        Test.assert(!nav.uncertain && (nav.progress-p[0]).abs()<=2);
        var start=nav.progress;
        var first=null;
        for (var t=1; t<=301; t++) {
            if (t==61) { nav.missing(); }
            nav.update(p[4],p[5],t*1000);
            if (nav.uncertain && nav.progress==start && nav.matched==0 && nav.ahead(4.0)==null && !nav.finalLeg()) {
                guarded++;
            } else if (!nav.uncertain && (nav.progress-start).abs()>150) {
                if (first==null) { first=t; }
                wrong++;
            }
            Test.assert(nav.distance<2 && !nav.off);
        }
        nav.update(p[6],p[7],302000);
        if (!nav.uncertain && (nav.progress-p[0]-2).abs()<=2) { recovered++; }
        System.println("DRIFT start="+p[0]+" firstWrong="+first+" after="+nav.progress+" uncertain="+nav.uncertain);
    }
    System.println("DRIFT wrong="+wrong+" hidden="+guarded+" recovered="+recovered);
    Test.assert(cases.size()==4 && wrong==0 && guarded==1204 && recovered==4);
    return true;
}

// 已偏航后，落在附近另一段 GPX 上不应把被拒绝的里程跳变当作返回。
(:test)
function wrongReturnTest(logger) {
    var sites=TrialSites.jumps() as Toybox.Lang.Array;
    var falseReturns=0;
    var validReturns=0;
    var stale=0;
    for (var i=0; i<sites.size(); i++) {
        var p=sites[i] as Toybox.Lang.Array;
        var nav=new Navigation();
        nav.update(p[2],p[3],0);
        Test.assert(!nav.uncertain && (nav.progress-p[0]).abs()<=2);
        // 先离开路线，隔离警报逻辑与折返分支的判断。
        for (var s=1; s<=16; s++) {
            nav.update(p[2]+40000,p[3],s*1000);
        }
        Test.assert(nav.off);
        var first=null;
        for (var t=17; t<=76; t++) {
            nav.update(p[4],p[5],t*1000);
            Test.assert(nav.uncertain && nav.distance<2 && nav.matched==0);
            if (!nav.off && first==null) { first=t; falseReturns++; }
        }
        var early=false;
        for (var j=77; j<=87; j++) {
            nav.update(p[6],p[7],j*1000);
            if (j<87 && !nav.off) { early=true; }
        }
        if (!early && !nav.off && !nav.uncertain && nav.label(87000).equals("ON ROUTE")) {
            validReturns++;
        }
        // 刚刚确认返回时，再次落到错误支路，不能继续显示旧的成功提示。
        nav.update(p[4],p[5],88000);
        if (nav.label(88000).equals("ON ROUTE")) { stale++; }
        System.println("RETURN start="+p[0]+" falseAt="+first+" end="+nav.label(88000));
    }
    System.println("RETURN false="+falseReturns+" confirmed="+validReturns+" stale="+stale);
    Test.assert(sites.size()==4 && falseReturns==0 && validReturns==4 && stale==0);
    return true;
}

// 模拟真实抄近路后，沿另一段路线向前走。不能一到达就确认，也不能一直卡住。
(:test)
function shortcutTest(logger) {
    var route=TrialSites.shortcut() as Toybox.Lang.Array;
    var nav=new Navigation();
    var origin=route[0] as Toybox.Lang.Array;
    nav.update(origin[1],origin[2],0);
    Test.assert(!nav.uncertain && (nav.progress-origin[0]).abs()<2);
    for (var s=1; s<=60; s++) {
        nav.update(origin[1]+40000,origin[2],s*1000);
    }
    Test.assert(nav.off);
    var accepted=null;
    var returned=null;
    for (var i=1; i<route.size(); i++) {
        var p=route[i] as Toybox.Lang.Array;
        var now=(60+i)*1000;
        nav.update(p[1],p[2],now);
        Test.assert(nav.distance<2);
        if (nav.uncertain) {
            Test.assert(accepted==null && nav.off && nav.matched==0 && nav.since==null);
            Test.assertEqual("ROUTE ?",nav.label(now));
        } else {
            if (accepted==null) { accepted=i-1; }
            Test.assert((nav.progress-p[0]).abs()<2);
            Test.assert(nav.off==(i-1<accepted+10));
            if (!nav.off && returned==null) {
                returned=i-1;
                Test.assertEqual("ON ROUTE",nav.label(now));
            }
        }
    }
    System.println("SHORTCUT accepted="+accepted+" returned="+returned+" progress="+nav.progress);
    Test.assert(accepted!=null && accepted>=10 && accepted<=12 && returned==accepted+10);
    return true;
}
