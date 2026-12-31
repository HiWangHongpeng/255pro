import Toybox.Graphics;

class TrailMap {
    var tiles as Toybox.Lang.Array;
    var fix as Toybox.Lang.Array or Null = null;
    var mode = 0;
    var zoom = 1;
    var panX = 0;
    var panY = 0;

    function initialize() {
        tiles = Offline.tiles();
    }

    function locate(location as Toybox.Position.Location or Null) as Void {
        fix = null;
        if (location != null) {
            var ll = location.toDegrees();
            fix = [128 + (ll[1]-Offline.LON)*Offline.SX,
                   128 + (Offline.LAT-ll[0])*Offline.SY];
        }
    }

    function render(dc) {
        var w = dc.getWidth();
        var h = dc.getHeight();
        var scale = (w < h ? w : h) * zoom / 260.0;
        var cx = 128;
        var cy = 128;
        var inside = fix != null && fix[0]>=0 && fix[0]<=256 && fix[1]>=0 && fix[1]<=256;
        if (inside) {
            cx = fix[0];
            cy = fix[1];
        }
        var ox = w/2 - (cx+panX)*scale;
        var oy = h/2 - (cy+panY)*scale;
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        var colors = [0xAA5500, 0xFFFFFF, 0x00FF00, 0x00FFFF];
        for (var i=0; i<16; i++) {
            var x = ox + (i%4)*64*scale;
            var y = oy + (i>>2)*64*scale;
            if (x>w || y>h || x+64*scale<0 || y+64*scale<0) { continue; }
            var tile = tiles[i] as Toybox.Lang.Array;
            var last = -1;
            for (var j=0; j<tile.size(); j++) {
                var v = tile[j];
                var kind = v>>28;
                if (kind != last) {
                    dc.setColor(colors[kind], Graphics.COLOR_BLACK);
                    dc.setPenWidth(kind==3 ? 3 : 1);
                    last = kind;
                }
                dc.drawLine((x+((v>>21)&127)*scale).toNumber(),
                            (y+((v>>14)&127)*scale).toNumber(),
                            (x+((v>>7)&127)*scale).toNumber(),
                            (y+(v&127)*scale).toNumber());
            }
        }
        dc.setPenWidth(1);
        if (inside) {
            dc.setColor(Graphics.COLOR_RED, Graphics.COLOR_BLACK);
            dc.fillCircle((w/2-panX*scale).toNumber(), (h/2-panY*scale).toNumber(), 5);
        } else {
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawText(w/2, h/6, Graphics.FONT_XTINY, fix==null ? "NO GPS" : "OUT", Graphics.TEXT_JUSTIFY_CENTER);
        }
    }
}
