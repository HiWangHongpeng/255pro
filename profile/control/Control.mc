import Toybox.Application;
import Toybox.Graphics;
import Toybox.WatchUi;

// 模拟器实验对照，仅显示活动计时秒数，不加载任何地图代码。
class ControlApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new TimerField()]; }
}

class TimerField extends WatchUi.DataField {
    var seconds = 0;
    function initialize() { DataField.initialize(); }
    function compute(info) {
        if (info.timerTime!=null) { seconds = info.timerTime/1000; }
    }
    function onUpdate(dc) {
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.clear();
        dc.drawText(dc.getWidth()/2,dc.getHeight()/2,Graphics.FONT_SMALL,
                    "CONTROL "+seconds+"s",Graphics.TEXT_JUSTIFY_CENTER);
    }
}
