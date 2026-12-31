import Toybox.Test;

(:test)
class ReplayTarget {
    var view;
    var chart;
    var timerTime = 0;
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
        if (index == 1) { view.onTimerPause(); }
        if (index == 2) { view.onTimerResume(); }
        if (index == 3) { view.onTimerLap(); }
        currentLocation = location;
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
