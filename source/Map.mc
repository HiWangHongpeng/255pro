import Toybox.Graphics;
import Toybox.Lang;
import Toybox.WatchUi;
import Toybox.Math;

class TrailMap {
    var index as Lang.Dictionary;
    var cache as Lang.Dictionary = {};
    var nav;
    var plan;
    var loads = 0;
    var rasterMode = true;
    var lastFix = 0;
    var left;
    var right;
    var top;
    var bottom;
    var fix as Toybox.Lang.Array or Null = null;
    var mode = 0;
    var zoom = 1;
    var panX = 0;
    var panY = 0;

    function initialize() {
        nav = new Navigation();
        plan = new ClimbPlan();
        index = Offline.images();
    }

    function locate(location as Toybox.Position.Location or Null) as Void {
        fix = null;
        if (location != null) {
            lastFix = Toybox.System.getTimer();
            var ll = location.toDegrees();
            fix = [128 + (ll[1]-Offline.LON)*Offline.SX,
                   128 + (Offline.LAT-ll[0])*Offline.SY];
            nav.update(((fix[0]-128)*Offline.MPP).toFloat(),
                       ((fix[1]-128)*Offline.MPP).toFloat(),lastFix);
        } else {
            nav.missing();
        }
    }

    function cell(value) {
        return Math.floor(value/64.0).toNumber();
    }

    function covered(x,y) {
        return x>=-262080 && x<262144 && y>=-262080 && y<262144 &&
            index.hasKey(cell(y)*10000+cell(x));
    }

    function refresh(l,t,r,b) {
        if (l==left && t==top && r==right && b==bottom) { return; }
        // 先移除已离开屏幕的资源，再载入新块，避免两套地图同时常驻。
        var keys = cache.keys();
        for (var i=0; i<keys.size(); i++) {
            var k = keys[i];
            var row = ((k+5000)/10000.0).toFloat();
            var y = Math.floor(row).toNumber();
            var x = k-y*10000;
            if (x<l || x>r || y<t || y>b) { cache.remove(k); }
        }
        for (var cy=t; cy<=b; cy++) {
            for (var cx=l; cx<=r; cx++) {
                var key = cy*10000+cx;
                if (index.hasKey(key) && !cache.hasKey(key)) {
                    cache[key] = WatchUi.loadResource(index[key]);
                    loads++;
                }
            }
        }
        left=l; top=t; right=r; bottom=b;
    }

    function render(dc) {
        var w = dc.getWidth();
        var h = dc.getHeight();
        if (rasterMode != (zoom==1)) {
            rasterMode = zoom==1;
            cache = {};
            left = null;
            index = rasterMode ? Offline.images() : Offline.index();
        }
        var scale = zoom;
        if (fix != null && Toybox.System.getTimer()-lastFix >= 5000) { locate(null); }
        var cx = Offline.START_X;
        var cy = Offline.START_Y;
        var inside = fix != null && covered(fix[0],fix[1]);
        if (inside) {
            cx = fix[0];
            cy = fix[1];
        }
        var ox = w/2 - (cx+panX)*scale;
        var oy = h/2 - (cy+panY)*scale;
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        var colors = [0xAA5500, 0xFFFFFF, 0x00FF00, 0x00FFFF];
        refresh(cell(-ox/scale),cell(-oy/scale),cell((w-ox)/scale),cell((h-oy)/scale));
        for (var row=top; row<=bottom; row++) {
            for (var col=left; col<=right; col++) {
                var key = row*10000+col;
                if (!cache.hasKey(key)) { continue; }
                var x = ox+col*64*scale;
                var y = oy+row*64*scale;
                if (rasterMode) {
                    dc.drawBitmap(ox.toNumber()+col*64,oy.toNumber()+row*64,cache[key]);
                    continue;
                }
                var tile = cache[key] as Lang.Array;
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
        }
        dc.setPenWidth(1);
        if (w>=200 && h>=200) {
            var meters = (50 * Offline.MPP / zoom).toNumber();
            var len = (meters*scale/Offline.MPP).toNumber();
            var start = (w-len)/2;
            var barY = (h*7)/8;
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawLine(start, barY, start+len, barY);
            dc.drawText(w/2, barY-Graphics.getFontHeight(Graphics.FONT_XTINY),
                Graphics.FONT_XTINY, meters.toString()+"m", Graphics.TEXT_JUSTIFY_CENTER);
        }
        if (!covered(cx+panX,cy+panY)) {
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawText(w/2,h/2,Graphics.FONT_XTINY,"NO MAP",Graphics.TEXT_JUSTIFY_CENTER);
        }
        if (fix!=null && w>=150 && h>=120) {
            dc.setColor(nav.off ? Graphics.COLOR_YELLOW : Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawText(w/2,h/9,Graphics.FONT_XTINY,nav.label(Toybox.System.getTimer()),Graphics.TEXT_JUSTIFY_CENTER);
        }
        if (inside && w>=230 && h>=230 && !nav.off && !nav.uncertain && nav.progress!=null) {
            plan.update(nav.progress);
            plan.draw(dc,(Toybox.System.getTimer()/4000)%4);
        }
        if (inside) {
            dc.setColor(Graphics.COLOR_RED, Graphics.COLOR_BLACK);
            dc.fillCircle((w/2-panX*scale).toNumber(), (h/2-panY*scale).toNumber(), 5);
        } else {
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawText(w/2, h/4, Graphics.FONT_XTINY, fix==null ? "NO GPS" : "OUT", Graphics.TEXT_JUSTIFY_CENTER);
        }
    }
}
