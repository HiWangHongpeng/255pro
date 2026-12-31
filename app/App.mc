import Toybox.Application;
import Toybox.Graphics;
import Toybox.WatchUi;
import Toybox.Position;

class Explorer extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() {
        var chart = new TrailMap();
        return [new MapView(chart), new Controls(chart)];
    }
}

class MapView extends WatchUi.View {
    var chart;
    var expiry = new Toybox.Timer.Timer();
    function initialize(model) {
        View.initialize();
        chart = model;
    }
    function onShow() {
        Position.enableLocationEvents(Position.LOCATION_CONTINUOUS, method(:receive));
    }
    function onHide() {
        expiry.stop();
        chart.locate(null);
        Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:receive));
    }
    function receive(info as Position.Info) as Void {
        accept(info.position,info.accuracy);
    }
    function accept(location,quality) {
        expiry.stop();
        chart.receiveFix(location,quality);
        if (chart.fix!=null) { expiry.start(method(:checkExpiry),5000,false); }
        WatchUi.requestUpdate();
    }
    // 只在定位流中断时触发，避免常驻刷新。
    function checkExpiry() as Void {
        if (chart.expire(Toybox.System.getTimer())) {
            WatchUi.requestUpdate();
        } else if (chart.fix!=null) {
            // 计时回调提前到达，按定时器允许的最小间隔复核。
            expiry.start(method(:checkExpiry),100,false);
        }
    }
    function onUpdate(dc) {
        chart.render(dc);
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.drawText(dc.getWidth()/2, dc.getHeight()*3/4, Graphics.FONT_XTINY,
                    chart.mode==0 ? "ZOOM" : (chart.mode==1 ? "E/W" : "N/S"),
                    Graphics.TEXT_JUSTIFY_CENTER);
    }
}

class Controls extends WatchUi.BehaviorDelegate {
    var chart;
    function initialize(model) {
        BehaviorDelegate.initialize();
        chart = model;
    }
    function onSelect() {
        chart.mode = (chart.mode+1)%3;
        WatchUi.requestUpdate();
        return true;
    }
    function change(direction) {
        if (chart.mode==0) {
            chart.zoom = direction>0 ? (chart.zoom<4 ? chart.zoom*2 : 4) : (chart.zoom>1 ? chart.zoom/2 : 1);
            chart.panX = 0;
            chart.panY = 0;
        } else if (chart.mode==1) {
            chart.panX += direction*24/chart.zoom;
        } else {
            chart.panY -= direction*24/chart.zoom;
        }
        WatchUi.requestUpdate();
        return true;
    }
    function onPreviousPage() { return change(1); }
    function onNextPage() { return change(-1); }
}
