import Toybox.Application;
import Toybox.Graphics;
import Toybox.WatchUi;

class FieldApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new TrailField()]; }
}

class TrailField extends WatchUi.DataField {
    var chart = null;
    var seconds = null;

    function initialize() {
        DataField.initialize();
        resetMap();
    }

    // 本次活动发生可捕获异常后释放地图。只在活动重置时重建，避免每帧重试。
    function resetMap() {
        chart = null;
        seconds = null;
        try {
            chart = new TrailMap();
        } catch (e) {
            chart = null;
        }
    }

    function onTimerReset() as Void { resetMap(); }

    function compute(info) {
        var timer = info.timerTime;
        seconds = timer==null ? null : (timer/1000).toNumber();
        if (chart==null) { return; }
        try {
            chart.receiveFix(info.currentLocation,info.currentLocationAccuracy);
        } catch (e) {
            chart = null;
        }
    }

    function timerText() {
        var s = seconds;
        if (s==null) { return "--:--:--"; }
        return (s/3600).format("%02d")+":"+((s/60)%60).format("%02d")+":"+(s%60).format("%02d");
    }

    function onUpdate(dc) {
        if (chart!=null) {
            try {
                chart.render(dc);
                return;
            } catch (e) {
                chart = null;
            }
        }
        // 清除可能只画了一半的地图，避免留下过期位置。计时来自原厂活动。
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.clear();
        var x = dc.getWidth()/2;
        var y = dc.getHeight()/2;
        var font = Graphics.FONT_XTINY;
        var h = Graphics.getFontHeight(font);
        dc.drawText(x,y-h,font,"MAP OFF",Graphics.TEXT_JUSTIFY_CENTER);
        dc.drawText(x,y,font,timerText(),Graphics.TEXT_JUSTIFY_CENTER);
    }
}
