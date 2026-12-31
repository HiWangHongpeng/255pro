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
    function initialize(model) {
        View.initialize();
        chart = model;
    }
    function onShow() {
        Position.enableLocationEvents(Position.LOCATION_CONTINUOUS, method(:receive));
    }
    function onHide() {
        Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:receive));
    }
    function receive(info as Position.Info) as Void {
        chart.locate(info.accuracy == Position.QUALITY_NOT_AVAILABLE ? null : info.position);
        WatchUi.requestUpdate();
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
