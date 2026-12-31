import Toybox.Position;
import Toybox.System;

// 只观察 SDK 的按需查询结果，不把它传给地图。时间相对首个非空时间戳。
class PeekApp extends Explorer {
    function initialize() { Explorer.initialize(); }
    function getInitialView() {
        var map = new ExplorerMap();
        return [new PeekView(map), new Controls(map)];
    }
}

class PeekView extends MapView {
    var observer = new Toybox.Timer.Timer();
    var origin = null;

    function initialize(model) { MapView.initialize(model); }

    function onShow() {
        MapView.onShow();
        observer.start(method(:peek),1000,true);
    }

    function onHide() {
        observer.stop();
        MapView.onHide();
    }

    function peek() as Void {
        var info = Position.getInfo();
        var delta = null;
        if (info.when!=null) {
            var stamp = info.when.value();
            if (origin==null) { origin = stamp; }
            delta = stamp-origin;
        }
        System.println("PEEK49,"+System.getTimer()+","+info.accuracy+","+
                       (info.position!=null ? 1 : 0)+","+delta);
    }
}
