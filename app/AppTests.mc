import Toybox.Test;

(:test)
class ReplayTarget {
    var chart;
    var view;
    var keys;
    function initialize() {
        chart = new ExplorerMap();
        view = new MapView(chart);
        keys = new Controls(chart);
    }
    function step(location, index) {
        chart.locate(location);
        if (index == 0) {
            keys.onPreviousPage();
            Test.assertEqual(2, chart.zoom);
        }
        if (index == 1) {
            keys.onPreviousPage();
            keys.onPreviousPage();
            Test.assertEqual(4, chart.zoom);
            keys.onSelect();
            keys.onPreviousPage();
            Test.assertEqual(chart.centerX+6, chart.focusX);
        }
        if (index == 2) {
            keys.onSelect();
            keys.onNextPage();
            Test.assert(chart.focusY!=null);
        }
        if (index == 3) {
            keys.onSelect();
            keys.onNextPage();
            keys.onNextPage();
            Test.assertEqual(1, chart.zoom);
            Test.assert(chart.focusX!=null && keys.onBack());
            Test.assert(chart.focusX==null && chart.focusY==null);
        }
    }
    function inject(location,quality) { view.accept(location,quality); }
    function finish() { view.expiry.stop(); }
}

(:test)
function nullTileTest(logger) {
    var chart = new CoverageMap();
    chart.failAt=2;
    var view = new MapView(chart);
    var buffer = Toybox.Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    view.onUpdate(dc);
    Test.assert(view.failed && chart.cache.size()==0 && chart.attempts==2);
    view.onHide();
    view.onShow();
    view.onUpdate(dc);
    Test.assert(!view.tracking && chart.attempts==2);
    return true;
}

(:test)
function browseTest(logger) {
    var chart = new ExplorerMap();
    var keys = new Controls(chart);
    var buffer = Toybox.Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    Test.assert(!keys.onBack());
    keys.onSelect();
    Test.assert(keys.onBack() && chart.mode==0 && chart.focusX==null);
    for (var z=1; z<=4; z*=2) {
        chart.zoom=z;
        chart.locate(null);
        chart.render(dc);
        var x=chart.centerX;
        var y=chart.centerY;
        keys.onSelect();
        keys.onPreviousPage();
        keys.onSelect();
        keys.onNextPage();
        var fx=x+24/z;
        var fy=y+24/z;
        chart.render(dc);
        var loads=chart.loads;
        // 从无定位开始浏览，连续移动后失锁、出图、恢复，再按 BACK。
        var samples = ReplayData.page(0) as Toybox.Lang.Array;
        for (var i=0; i<16 && i<samples.size(); i++) {
            var point=samples[i] as Toybox.Lang.Array;
            chart.locate(new Toybox.Position.Location({
                :longitude=>point[0], :latitude=>point[1], :format=>:degrees
            }));
            chart.render(dc);
            Test.assert(chart.centerX==chart.fix[0] && chart.centerY==chart.fix[1]);
            Test.assert(chart.focusX==fx && chart.focusY==fy && chart.loads==loads);
        }
        x=chart.centerX;
        y=chart.centerY;
        chart.locate(null);
        chart.render(dc);
        chart.fix=[-300000,128];
        chart.lastFix=Toybox.System.getTimer();
        chart.render(dc);
        Test.assert(chart.focusX==fx && chart.focusY==fy && chart.loads==loads);
        Test.assert(chart.centerX==x && chart.centerY==y);
        keys.onPreviousPage();
        keys.onPreviousPage();
        Test.assertEqual(fy-48/z,chart.focusY);
        keys.onSelect();
        if (z==4) { keys.onNextPage(); } else { keys.onPreviousPage(); }
        chart.render(dc);
        Test.assert(chart.focusX==fx && chart.focusY==fy-48/z);
        var zoom=chart.zoom;
        Test.assert(zoom!=z && keys.onBack() && !keys.onBack());
        chart.render(dc);
        Test.assert(chart.mode==0 && chart.zoom==zoom && chart.focusX==null && chart.focusY==null);
        Test.assert(chart.centerX==x && chart.centerY==y);
        keys.onSelect();
        keys.onNextPage();
        Test.assertEqual(x-24/zoom,chart.focusX);
        chart.fix=[Offline.START_X,Offline.START_Y];
        chart.lastFix=Toybox.System.getTimer();
        chart.render(dc);
        Test.assert(keys.onBack() && chart.mode==0 && chart.zoom==zoom);
        chart.render(dc);
        Test.assert(chart.centerX==Offline.START_X && chart.centerY==Offline.START_Y);
    }
    return true;
}
