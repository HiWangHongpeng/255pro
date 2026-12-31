import Toybox.Test;

(:test)
class ReplayTarget {
    var view;
    var chart;
    var timerTime = 0;
    var timerState = null;
    var currentLocation;
    var currentLocationAccuracy = Toybox.Position.QUALITY_GOOD;
    function inject(location,quality) {
        currentLocationAccuracy = quality;
        step(location,-1);
    }
    function initialize() {
        view = new TrailField();
        chart = view.chart;
        view.onTimerStart();
    }
    function step(location, index) {
        currentLocation = location;
        if (index == 1) {
            // 连续回放必须匹配每个拐点。暂停时冻结进度，恢复时仍在同一位置。
            var saved = chart.nav.progress;
            view.onTimerPause();
            view.compute(self);
            Test.assert(chart.paused && chart.nav.progress==saved);
            view.onTimerResume();
        }
        if (index == 3) { view.onTimerLap(); }
        view.compute(self);
        Test.assert(currentLocation == location);
    }
    function finish() {
        Test.assert(view.chart!=null);
        view.onTimerStop();
        view.onTimerReset();
        Test.assert(view.chart!=null);
        chart = view.chart;
        Test.assert(chart.nav.progress==null && !chart.nav.off && chart.fix==null);
    }
}

(:test)
class BrokenMap extends TrailMap {
    function initialize() { TrailMap.initialize(); }
    function locate(location as Toybox.Position.Location or Null) as Void {
        throw new Toybox.Lang.Exception();
    }
    function loadTile(resource) {
        throw new Toybox.Lang.Exception();
    }
}

(:test)
function fallbackTest(logger) {
    var target = new ReplayTarget();
    var view = target.view;
    var bitmap = Toybox.Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = bitmap.get().getDc();
    var point = (ReplayData.page(0) as Toybox.Lang.Array)[0] as Toybox.Lang.Array;
    var loc = new Toybox.Position.Location({:latitude=>point[1],:longitude=>point[0],:format=>:degrees});
    target.timerTime = 64000;
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    view.onTimerPause();
    target.inject(loc,Toybox.Position.QUALITY_LAST_KNOWN);
    view.onUpdate(dc);
    Test.assert(view.chart!=null && view.chart.fix==null);
    Test.assertEqual("00:01:04",view.timerText());
    view.onTimerResume();
    target.timerTime = 65000;
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    view.onUpdate(dc);
    Test.assert(view.chart!=null && view.chart.fix!=null);
    Test.assertEqual("00:01:05",view.timerText());
    view.chart = new BrokenMap();
    target.timerTime = null;
    view.compute(target);
    Test.assert(view.chart==null);
    Test.assertEqual("--:--:--",view.timerText());
    view.onUpdate(dc);
    target.timerTime = 36061999;
    view.compute(target);
    Test.assertEqual("10:01:01",view.timerText());
    view.onTimerLap();
    view.onTimerPause();
    view.onTimerResume();
    view.onUpdate(dc);
    Test.assert(view.chart==null);
    view.onTimerReset();
    Test.assert(view.chart!=null && view.seconds==null);
    view.chart = new BrokenMap();
    view.onUpdate(dc);
    Test.assert(view.chart==null);
    target.timerTime = 2000;
    view.compute(target);
    view.onUpdate(dc);
    Test.assertEqual("00:00:02",view.timerText());
    Test.assert(view.chart==null);
    view.onTimerReset();
    view.onUpdate(dc);
    Test.assert(view.chart!=null && view.chart.loads>0);
    return true;
}

(:test)
function nullTileTest(logger) {
    var target = new ReplayTarget();
    var view = target.view;
    var chart = new CoverageMap();
    chart.failAt=2;
    view.chart=chart;
    var buffer = Toybox.Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    target.timerTime=61000;
    view.compute(target);
    view.onUpdate(dc);
    Test.assert(view.chart==null && chart.attempts==2 && chart.loads==1);
    Test.assertEqual("00:01:01",view.timerText());
    view.onTimerPause();
    view.onUpdate(dc);
    view.onTimerResume();
    view.onTimerLap();
    target.timerTime=67000;
    view.compute(target);
    view.onUpdate(dc);
    Test.assert(view.chart==null && chart.attempts==2);
    Test.assertEqual("00:01:07",view.timerText());
    view.onTimerReset();
    view.onUpdate(dc);
    Test.assert(view.chart!=null && view.chart.loads>0);
    return true;
}

// 分别检查自动暂停事件、手动停止和中途加载时的状态快照。
(:test)
function pauseNavigationTest(logger) {
    var target = new ReplayTarget();
    var view = target.view;
    var map = view.chart;
    var nav = map.nav;
    var start = (ReplayData.page(0) as Toybox.Lang.Array)[0] as Toybox.Lang.Array;
    var loc = new Toybox.Position.Location({:latitude=>start[1],:longitude=>start[0],:format=>:degrees});
    var far = new Toybox.Position.Location({:latitude=>start[1]+0.6,:longitude=>start[0],:format=>:degrees});
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    var base = nav.progress;
    var matched = nav.matched;
    Test.assert(base!=null && !nav.off);
    // 即使已有 14 秒偏航候选，也不得把暂停时间拼到后面。
    nav.since=Toybox.System.getTimer()-14000;
    nav.trial=[1,2,3,4,5,6,7];
    view.onTimerPause();
    view.onTimerLap();
    target.timerTime=12000;
    target.inject(far,Toybox.Position.QUALITY_GOOD);
    Test.assert(map.paused && map.fix!=null && nav.last==null);
    Test.assert(nav.progress==base && nav.matched==matched && nav.since==null && nav.trial==null);
    Test.assertEqual("00:00:12",view.timerText());
    target.inject(null,Toybox.Position.QUALITY_NOT_AVAILABLE);
    Test.assert(map.paused && map.fix==null);
    target.inject(far,Toybox.Position.QUALITY_GOOD);
    view.onTimerResume();
    Test.assert(!map.paused && map.fix==null);
    target.inject(far,Toybox.Position.QUALITY_GOOD);
    Test.assert(!nav.off && nav.since!=null && nav.recovered==null);
    var first=nav.since;
    for (var i=1; i<=15; i++) {
        nav.matchPoint(0,65000,first+i*1000);
        Test.assert(nav.off==(i==15));
    }
    // 已确认的偏航要在恢复后重新连续观察 10 秒才可解除。
    view.onTimerStop();
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    Test.assert(map.paused && nav.off && nav.since==null);
    view.onTimerStart();
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    Test.assert(!map.paused && nav.off && nav.since!=null);
    first=nav.since;
    var x=nav.previousX;
    var y=nav.previousY;
    for (var j=1; j<=10; j++) {
        nav.matchPoint(x,y,first+j*1000);
        Test.assert(nav.off==(j<10));
    }
    target.timerState=Toybox.Activity.TIMER_STATE_STOPPED;
    target.inject(far,Toybox.Position.QUALITY_GOOD);
    Test.assert(map.paused && nav.returned==null);
    target.timerState=Toybox.Activity.TIMER_STATE_PAUSED;
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    Test.assert(map.paused && nav.last==null);
    target.timerState=Toybox.Activity.TIMER_STATE_ON;
    target.inject(loc,Toybox.Position.QUALITY_GOOD);
    Test.assert(!map.paused && nav.last!=null && nav.recovered==null);
    // 另测暂停时越过未观测的直角弯。不能按直线位移确认 1200 米路线进度。
    nav = new Navigation();
    map.nav = nav;
    nav.lines = [0,0,600,0,0,600,600,0,0,600,600,600];
    nav.matchPoint(0.0,0.0,0);
    view.onTimerPause();
    view.onTimerResume();
    nav.matchPoint(600.0,600.0,2000);
    Test.assert(nav.uncertain && nav.progress==0 && !nav.off);
    view.onTimerPause();
    view.onTimerReset();
    Test.assert(!view.chart.paused && view.chart.nav.progress==null);
    return true;
}

(:test)
class MockMemory extends FieldMemory {
    var reading = 0;
    var calls = 0;
    var draws = 0;
    var reject = false;

    function initialize() { FieldMemory.initialize(); }

    function readBytes() {
        calls++;
        if (reject) { throw new Toybox.Lang.Exception(); }
        return reading;
    }

    function draw(dc) {
        draws++;
        if (reject) { throw new Toybox.Lang.Exception(); }
        FieldMemory.draw(dc);
    }
}

(:test)
function sampleMemoryTest(logger) {
    var meter = new MockMemory();
    meter.reading = 105000;
    for (var i=0; i<72000; i++) {
        meter.reading = i==45000 ? 209920 : 105000;
        meter.sample();
    }
    Test.assert(meter.available && meter.high==205*1024 && meter.samples==72000);
    meter.reading = 209921;
    meter.sample();
    Test.assert(meter.high==209921 && meter.samples==72001);
    meter.reject = true;
    meter.sample();
    meter.reject = false;
    meter.sample();
    Test.assert(!meter.available && meter.samples==72001 && meter.calls==72002);
    meter = new MockMemory();
    meter.sample();
    Test.assert(!meter.available && meter.samples==0);
    return true;
}

(:test)
function pausedMemoryTest(logger) {
    var target = new ReplayTarget();
    var view = target.view;
    var buf = Toybox.Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buf.get().getDc();
    var meter = new MockMemory();
    view.memory = meter;
    meter.reading=120000;
    target.inject(null,Toybox.Position.QUALITY_NOT_AVAILABLE);
    meter.reading=110000;
    view.onUpdate(dc);
    Test.assert(meter.samples==2 && meter.draws==0 && meter.high==120000);
    view.onTimerPause();
    view.onUpdate(dc);
    Test.assert(meter.samples==3 && meter.draws==1);
    view.onTimerResume();
    view.onUpdate(dc);
    Test.assert(meter.samples==4 && meter.draws==1);
    view.onTimerStop();
    meter.reject=true;
    view.onUpdate(dc);
    Test.assert(view.chart!=null && view.memory==null && meter.draws==2);
    view.onTimerStart();
    view.onUpdate(dc);
    Test.assert(view.chart!=null && !view.chart.paused);
    view.onTimerReset();
    Test.assert(view.memory!=null && view.memory.high==0 && view.memory.samples==0);
    view.onUpdate(dc);
    Test.assert(view.memory.samples==1 && view.memory.high>0);
    return true;
}

// 从原厂 compute 入口检查偏航状态边沿。通过替身计数，不依赖主机是否有振动马达。
(:test)
class WarningField extends TrailField {
    var requests = 0;
    var checks = 0;
    var enabled = true;
    var fail = false;
    var reject = false;
    function initialize() { TrailField.initialize(); }
    function canVibrate() {
        checks++;
        if (reject) { throw new Toybox.Lang.Exception(); }
        return enabled;
    }
    function pulse() {
        requests++;
        if (fail) { throw new Toybox.Lang.Exception(); }
    }
}

(:test)
function offRoutePulseTest(logger) {
    var target = new ReplayTarget();
    var field = new WarningField();
    target.view = field;
    var start = (ReplayData.page(0) as Toybox.Lang.Array)[0] as Toybox.Lang.Array;
    var here = new Toybox.Position.Location({:latitude=>start[1],:longitude=>start[0],:format=>:degrees});
    var far = new Toybox.Position.Location({:latitude=>start[1]+0.6,:longitude=>start[0],:format=>:degrees});
    var good = Toybox.Position.QUALITY_GOOD;
    // 未知状态且没有开始回调时，预览仍有位置。
    target.inject(far,good);
    Test.assert(field.chart.waiting && field.chart.fix!=null && field.chart.nav.since==null);
    target.timerState=Toybox.Activity.TIMER_STATE_OFF;
    target.inject(far,good);
    Test.assert(field.chart.nav.last==null && field.checks==0);
    target.timerState=Toybox.Activity.TIMER_STATE_ON;
    target.inject(far,good);
    Test.assert(!field.chart.waiting && !field.chart.nav.off && field.chart.nav.since!=null);
    field.chart.nav.since=Toybox.System.getTimer()-15000;
    target.inject(far,good);
    Test.assert(field.chart.nav.off && field.requests==1);
    target.timerState=null;
    for (var i=0; i<30; i++) { target.inject(far,good); }
    field.onTimerPause();
    target.inject(here,good);
    field.onTimerResume();
    target.inject(far,good);
    target.inject(null,Toybox.Position.QUALITY_NOT_AVAILABLE);
    target.inject(far,good);
    Test.assert(field.chart.nav.off && field.checks==1 && field.requests==1);
    for (var pass=0; pass<4; pass++) {
        target.inject(here,good);
        field.chart.nav.since=Toybox.System.getTimer()-10000;
        target.inject(here,good);
        Test.assert(!field.chart.nav.off);
        field.enabled=pass!=0;
        field.reject=pass==1;
        field.fail=pass==2;
        target.inject(far,good);
        field.chart.nav.since=Toybox.System.getTimer()-15000;
        target.inject(far,good);
        target.inject(far,good);
        Test.assert(field.chart!=null && field.chart.nav.off && field.checks==pass+2);
        Test.assert(field.requests==(pass<2 ? 1 : pass));
    }
    target.timerState=Toybox.Activity.TIMER_STATE_OFF;
    target.inject(far,good);
    Test.assert(field.chart.waiting && !field.chart.nav.off && field.chart.nav.since==null);
    target.timerState=null;
    field.onTimerStart();
    target.inject(far,good);
    field.chart.nav.since=Toybox.System.getTimer()-15000;
    target.inject(far,Toybox.Position.QUALITY_LAST_KNOWN);
    target.inject(far,good);
    Test.assert(!field.chart.nav.off && field.requests==3 && field.checks==5);
    field.onTimerReset();
    Test.assert(field.chart.waiting && field.chart.nav.since==null);
    Toybox.System.println("PULSE checks="+field.checks+" requests="+field.requests+" map=ok");
    return true;
}

(:test)
function pulseApiTest(logger) {
    var field = new TrailField();
    var settings = Toybox.System.getDeviceSettings();
    var enabled = field.canVibrate();
    Toybox.System.println("VIBRATE supported="+(Toybox.Attention has :vibrate)+" on="+settings.vibrateOn+" dnd="+settings.doNotDisturb+" allowed="+enabled);
    Test.assert(enabled==((Toybox.Attention has :vibrate) && settings.vibrateOn && !settings.doNotDisturb));
    if (enabled) {
        field.pulse();
        Toybox.System.println("VIBRATE call returned");
    }
    return true;
}
