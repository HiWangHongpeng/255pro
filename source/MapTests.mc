import Toybox.Test;
import Toybox.Position;
import Toybox.Graphics;

(:test)
function locationTest(logger) {
    var chart = new TrailMap();
    Test.assert(chart.fix == null);
    chart.locate(new Position.Location({
        :latitude => Offline.LAT, :longitude => Offline.LON, :format => :degrees
    }));
    var xy = chart.fix;
    Test.assert(xy != null && xy[0] > 127 && xy[0] < 129 && xy[1] > 127 && xy[1] < 129);
    chart.locate(null);
    Test.assert(chart.fix == null);
    return true;
}

(:test)
function renderTest(logger) {
    var chart = new TrailMap();
    Test.assertEqual(16, chart.tiles.size());
    var buffer = Graphics.createBufferedBitmap({:width => 260, :height => 260});
    var dc = buffer.get().getDc();
    chart.render(dc);
    chart.fix = [128, 128];
    chart.render(dc);
    chart.zoom = 4;
    chart.panX = 24;
    chart.panY = -24;
    chart.render(dc);
    chart.fix = [-1, 128];
    chart.render(dc);
    return true;
}
