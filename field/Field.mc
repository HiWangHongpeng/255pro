import Toybox.Application;
import Toybox.Activity;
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

    // 只观察原厂计时。自动暂停与手动停止使用不同的事件对。
    function setPaused(value) {
        if (chart==null) { return; }
        try {
            chart.setPaused(value);
        } catch (e) {
            chart = null;
        }
    }

    function onTimerPause() as Void { setPaused(true); }
    function onTimerStop() as Void { setPaused(true); }
    function onTimerStart() as Void { setPaused(false); }
    function onTimerResume() as Void { setPaused(false); }
    function onTimerReset() as Void { resetMap(); }

    function compute(info) {
        var timer = info.timerTime;
        seconds = timer==null ? null : (timer/1000).toNumber();
        if (chart==null) { return; }
        try {
            // 字段可能在暂停中途载入。没有状态时沿用回调，不以计时数字停顿推断暂停。
            var state = info.timerState;
            if (state==Activity.TIMER_STATE_PAUSED || state==Activity.TIMER_STATE_STOPPED) {
                chart.setPaused(true);
            } else if (state==Activity.TIMER_STATE_ON) {
                chart.setPaused(false);
            }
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
