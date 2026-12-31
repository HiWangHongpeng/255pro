import Toybox.Test;
import Toybox.Math;
import Toybox.System;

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
