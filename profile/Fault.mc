// 仅用于模拟器。第十二次有效定位后清空缓存，在接下来的首次加载中抛出异常。
class FaultApp extends FieldApp {
    function initialize() { FieldApp.initialize(); }
    function getInitialView() {
        var field = new TrailField();
        field.chart = new FaultMap();
        return [field];
    }
}

class FaultMap extends TrailMap {
    var fixes = 0;
    function initialize() { TrailMap.initialize(); }
    function locate(location as Toybox.Position.Location or Null) as Void {
        TrailMap.locate(location);
        if (location!=null) {
            fixes++;
            if (fixes==12) { cache = {}; left = null; }
        }
    }
    function loadTile(resource) {
        if (fixes>=12) {
            Toybox.System.println("FAULT: simulated tile load failure");
            throw new Toybox.Lang.Exception();
        }
        return TrailMap.loadTile(resource);
    }
}
