import Toybox.Application;
import Toybox.WatchUi;

class FieldApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new TrailField()]; }
}

class TrailField extends WatchUi.DataField {
    var chart;
    function initialize() {
        DataField.initialize();
        chart = new TrailMap();
    }
    function onTimerReset() as Void {
        chart.locate(null);
        chart.nav = new Navigation();
    }
    function compute(info) {
        chart.locate(info.currentLocation);
    }
    function onUpdate(dc) { chart.render(dc); }
}
