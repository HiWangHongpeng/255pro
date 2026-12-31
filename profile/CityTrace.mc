import Toybox.System;

// 仅在模拟器诊断构建使用。记录整数地图像素和程序内时钟，不改变定位和绘制顺序。
class CityTrace extends CombinedMap {
    function initialize() { CombinedMap.initialize(); }

    function receiveFix(location,quality) {
        var start = System.getTimer();
        CombinedMap.receiveFix(location,quality);
        var finish = System.getTimer();
        if (!waiting && !paused) {
            if (fix!=null) {
                System.println("FIX,"+start+","+finish+","+cityX(fix[0])+","+cityY(fix[1]));
            } else {
                System.println("EMPTY,"+start+","+finish);
            }
        }
    }

    function render(dc) {
        var start = System.getTimer();
        CombinedMap.render(dc);
        var finish = System.getTimer();
        if (!waiting && !paused && fix!=null) {
            System.println("DRAW,"+start+","+finish+","+cityX(centerX)+","+cityY(centerY));
        }
    }
}
