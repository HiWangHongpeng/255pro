import Toybox.Test;

(:test)
class ReplayTarget {
    var chart;
    var view;
    var keys;
    function initialize() {
        chart = new TrailMap();
        view = new MapView(chart);
        keys = new Controls(chart);
    }
    function step(location, index) {
        chart.locate(location);
        if (index == 0) {
            keys.onPreviousPage();
            Test.assertEqual(2, chart.zoom);
        }
        if (index == 1) {
            keys.onPreviousPage();
            keys.onPreviousPage();
            Test.assertEqual(4, chart.zoom);
            keys.onSelect();
            keys.onPreviousPage();
            Test.assertEqual(6, chart.panX);
        }
        if (index == 2) {
            keys.onSelect();
            keys.onNextPage();
            Test.assertEqual(6, chart.panY);
        }
        if (index == 3) {
            keys.onSelect();
            keys.onNextPage();
            keys.onNextPage();
            Test.assertEqual(1, chart.zoom);
            Test.assertEqual(0, chart.panX);
            Test.assertEqual(0, chart.panY);
        }
    }
    function inject(location,quality) { view.accept(location,quality); }
    function finish() { view.expiry.stop(); }
}
