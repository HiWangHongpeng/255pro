import Toybox.Test;

(:test)
class ReplayTarget {
    var view;
    var chart;
    var currentLocation;
    function initialize() {
        view = new TrailField();
        chart = view.chart;
        view.onTimerStart();
    }
    function step(location, index) {
        if (index == 1) { view.onTimerPause(); }
        if (index == 2) { view.onTimerResume(); }
        if (index == 3) { view.onTimerLap(); }
        currentLocation = location;
        view.compute(self);
        Test.assert(currentLocation == location);
    }
    function finish() {
        view.onTimerStop();
        view.onTimerReset();
        Test.assert(chart.nav.progress==null && !chart.nav.off && chart.fix==null);
    }
}
