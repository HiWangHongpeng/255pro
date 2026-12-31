import Toybox.Application;
import Toybox.Graphics;
import Toybox.WatchUi;
import Toybox.Position;

class Explorer extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() {
        var chart = new ExplorerMap();
        return [new MapView(chart), new Controls(chart)];
    }
}

class ExplorerMap extends TrailMap {
    function initialize() { TrailMap.initialize(); }

    // 合并倍率、按键模式与比例尺，避免在 260 像素圆屏上叠字。
    function drawScale(dc,w,h,scale) {
        var meters = (50*Offline.MPP/scale).toNumber();
        var len = (meters*scale/Offline.MPP).toNumber();
        var action = mode==0 ? "ZOOM" : (mode==1 ? "E/W" : "N/S");
        var text = scale.toString()+"x "+action+(focusX==null ? "  " : " BACK  ")+meters+"m";
        var font = Graphics.FONT_XTINY;
        var width = dc.getTextWidthInPixels(text,font);
        var y = h*7/8;
        var height = Graphics.getFontHeight(font);
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle((w-width)/2-3,y-height-6,width+6,height+9);
        dc.setColor(focusX==null ? Graphics.COLOR_WHITE : Graphics.COLOR_YELLOW,Graphics.COLOR_BLACK);
        dc.drawText(w/2,y-height-6,font,text,Graphics.TEXT_JUSTIFY_CENTER);
        var start = (w-len)/2;
        dc.drawLine(start,y,start+len,y);
        dc.drawLine(start,y-4,start,y+1);
        dc.drawLine(start+len,y-4,start+len,y+1);
    }
}

class MapView extends WatchUi.View {
    var chart;
    var failed = false;
    var tracking = false;
    var expiry = new Toybox.Timer.Timer();
    function initialize(model) {
        View.initialize();
        chart = model;
    }
    function onShow() {
        if (failed) { return; }
        Position.enableLocationEvents(Position.LOCATION_CONTINUOUS, method(:receive));
        tracking = true;
    }
    function onHide() { stopTracking(); }
    function stopTracking() {
        expiry.stop();
        chart.locate(null);
        if (tracking) {
            tracking = false;
            Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:receive));
        }
    }
    function disableMap() {
        failed = true;
        chart.cache = {};
        stopTracking();
    }
    function receive(info as Position.Info) as Void {
        if (tracking) { accept(info.position,info.accuracy); }
    }
    function accept(location,quality) {
        if (failed) { return; }
        expiry.stop();
        try {
            chart.receiveFix(location,quality);
        } catch (e) {
            disableMap();
        }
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
        if (!failed) {
            try {
                chart.render(dc);
            } catch (e) {
                disableMap();
            }
        }
        if (failed) {
            dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
            dc.clear();
            dc.drawText(dc.getWidth()/2,dc.getHeight()/2,Graphics.FONT_XTINY,
                        "MAP OFF",Graphics.TEXT_JUSTIFY_CENTER);
            return;
        }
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
        } else {
            if (chart.focusX==null) {
                chart.focusX = chart.centerX;
                chart.focusY = chart.centerY;
            }
            var step = direction*24/chart.zoom;
            if (chart.mode==1) { chart.focusX += step; }
            else { chart.focusY -= step; }
        }
        WatchUi.requestUpdate();
        return true;
    }
    function onBack() as Toybox.Lang.Boolean {
        if (chart.focusX==null && chart.mode==0) { return false; }
        chart.focusX = null;
        chart.focusY = null;
        chart.mode = 0;
        WatchUi.requestUpdate();
        return true;
    }
    function onPreviousPage() { return change(1); }
    function onNextPage() { return change(-1); }
}
