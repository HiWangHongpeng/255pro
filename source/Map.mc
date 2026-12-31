import Toybox.Graphics;
import Toybox.Lang;
import Toybox.WatchUi;
import Toybox.Math;

class TrailMap {
    var cache as Lang.Dictionary = {};
    var nav;
    var plan;
    var loads = 0;
    var rasterMode = true;
    var lastFix = 0;
    var stale = false;
    var paused = false;
    var waiting = false;
    var centerX = Offline.START_X;
    var centerY = Offline.START_Y;
    var left;
    var right;
    var top;
    var bottom;
    var fix as Toybox.Lang.Array or Null = null;
    var mode = 0;
    var zoom = 1;
    // 两轴均为 null 时跟随定位。浏览时使用固定的地图坐标，与屏幕倍率无关。
    var focusX = null;
    var focusY = null;

    function initialize() { resetRoute(); }

    function resetRoute() {
        nav = new Navigation();
        plan = new ClimbPlan();
    }

    // 原厂计时暂停时保持地图跟随，但停止里程匹配和偏航判断。
    function setPaused(value) {
        if (waiting) {
            waiting = false;
            fix = null;
            stale = false;
        }
        if (paused==value) { return; }
        paused = value;
        nav.missing();
        // 暂停与失锁分开处理，不让恢复后的首点触发虚假的 GPS OK。
        nav.last = null;
        nav.lost = false;
        if (!paused) { fix = null; stale = false; }
    }

    function receiveFix(location,quality) {
        // null 表示字段没有质量信息，不能根据坐标未移动判断定位失效。
        if (quality==Toybox.Position.QUALITY_NOT_AVAILABLE ||
                quality==Toybox.Position.QUALITY_LAST_KNOWN) {
            locate(null);
        } else {
            locate(location);
        }
    }

    function expire(now) {
        if (fix!=null && now-lastFix>=5000) {
            locate(null);
            // 回调超时只能证明位置过期。静止与失锁均可能没有新回调。
            stale = true;
            return true;
        }
        return false;
    }

    function locate(location as Toybox.Position.Location or Null) as Void {
        stale = false;
        fix = null;
        if (location != null) {
            lastFix = Toybox.System.getTimer();
            var ll = location.toDegrees();
            fix = [128 + (ll[1]-Offline.LON)*Offline.SX,
                   128 + (Offline.LAT-ll[0])*Offline.SY];
            if (paused || waiting) { return; }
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
            Offline.tile(cell(y)*10000+cell(x),!rasterMode)!=null;
    }

    function loadTile(resource) {
        return WatchUi.loadResource(resource);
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
                // 编译器限制为 ±4095 格。任意平移时避免超界列与其他行共用索引。
                if (cx < -4095 || cx > 4095 || cy < -4095 || cy > 4095) { continue; }
                var key = cy*10000+cx;
                if (!cache.hasKey(key)) {
                    var resource = Offline.tile(key,!rasterMode);
                    if (resource==null) { continue; }
                    var loaded = loadTile(resource);
                    // 已编入索引但读取失败，不能当作走廊外的空白区域。
                    if (loaded==null) { throw new Lang.Exception(); }
                    cache[key] = loaded;
                    loads++;
                }
            }
        }
        left=l; top=t; right=r; bottom=b;
    }

    // 编码低 12 位为块内 x、y，高位为带 500 米偏移的高程。
    function drawContour(dc,key,x,y,w,h) {
        if (w<230 || h<230 || y>h/2+20 || y+64*zoom<h/2-42) { return; }
        var code = Offline.contour(key);
        if (code==null) { return; }
        var px = x+(code&63)*zoom;
        var py = y+((code>>6)&63)*zoom;
        var dx = (px-w/2).abs();
        var dy = py-h/2;
        // 暂停页的内存框从中心下方 16 像素开始。完整让开最多 24 像素高的数字。
        if (paused && dy>=4) { return; }
        if (dy < -42 || dy>20 || dx>92 || (dx<32 && dy.abs()<20)) { return; }
        var text = ((code>>12)-500).toString();
        var width = dc.getTextWidthInPixels(text,Graphics.FONT_XTINY);
        var height = Graphics.getFontHeight(Graphics.FONT_XTINY);
        if (width>42 || height>24) { return; }
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle(px-width/2-1,py-height/2,width+2,height);
        dc.setColor(0xFFAA55,Graphics.COLOR_BLACK);
        dc.drawText(px,py-height/2,Graphics.FONT_XTINY,text,Graphics.TEXT_JUSTIFY_CENTER);
    }

    // 只标记未打包的区域。线宽和间距与缩放无关，端点不侵入相邻瓦片。
    function drawGap(dc,x,y,size) {
        dc.setColor(0x555555,Graphics.COLOR_BLACK);
        dc.setPenWidth(1);
        var end = size-1;
        for (var offset=16; offset<size; offset+=32) {
            dc.drawLine(x,y+offset,x+offset,y);
            dc.drawLine(x+offset,y+end,x+end,y+offset);
        }
    }

    function drawAhead(dc,w,h,arrow as Lang.Array or Null) {
        if (arrow==null || arrow[1]+4>=h*72/100-h/2-26) { return; }
        var x=w/2+arrow[0];
        var y=h/2+arrow[1];
        var dx=arrow[2];
        var dy=arrow[3];
        // 黑色描边隔开路线和浅色道路。两翼从箭头尖端向后、向两侧展开。
        for (var pass=0; pass<2; pass++) {
            dc.setColor(pass==0 ? Graphics.COLOR_BLACK : 0xFFFF00,Graphics.COLOR_BLACK);
            dc.setPenWidth(pass==0 ? 5 : 3);
            dc.drawLine(x.toNumber(),y.toNumber(),(x-dx+dy*0.7).toNumber(),(y-dy-dx*0.7).toNumber());
            dc.drawLine(x.toNumber(),y.toNumber(),(x-dx-dy*0.7).toNumber(),(y-dy+dx*0.7).toNumber());
        }
        dc.setPenWidth(1);
    }

    // 旗杆下端是 GPX 末点。向外展开旗面，避开中央定位点和上下两组文字。
    function drawFinish(dc,w,h,mpp) {
        if (!nav.finalLeg()) { return false; }
        var dx=(Offline.END_X-nav.previousX)/mpp;
        var dy=(Offline.END_Y-nav.previousY)/mpp;
        if (dx.abs()>w/2-40 || dy< -h/2+91 || dy>h*72/100-h/2-28) { return false; }
        var x=(w/2+dx).toNumber();
        var y=(h/2+dy).toNumber();
        var left=dx<0 ? x-12 : x;
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle(x-2,y-19,5,21);
        dc.fillRectangle(left-1,y-19,14,11);
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.fillRectangle(x-1,y-18,3,19);
        for (var i=0; i<3; i++) {
            for (var j=i%2; j<4; j+=2) {
                dc.fillRectangle(left+3*j,y-18+i*3,3,3);
            }
        }
        return true;
    }

    function drawScale(dc,w,h,scale) {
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
    }

    // 把逐块绘制的局部变量限制在刷新之后，给字段载入资源留出栈空间。
    function paintTiles(dc,w,h,scale,ox,oy) {
        var colors = [0xAA5500, 0xFFFFFF, 0x00FF00, 0x00FFFF];
        for (var row=top; row<=bottom; row++) {
            for (var col=left; col<=right; col++) {
                var key = row*10000+col;
                if (!cache.hasKey(key)) {
                    drawGap(dc,ox.toNumber()+col*64*scale,oy.toNumber()+row*64*scale,64*scale);
                    continue;
                }
                var x = ox+col*64*scale;
                var y = oy+row*64*scale;
                if (rasterMode) {
                    dc.drawBitmap(ox.toNumber()+col*64,oy.toNumber()+row*64,cache[key]);
                    drawContour(dc,key,ox.toNumber()+col*64,oy.toNumber()+row*64,w,h);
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
                drawContour(dc,key,x.toNumber(),y.toNumber(),w,h);
            }
        }
    }

    function useRaster() { return zoom==1; }

    function render(dc) {
        var w = dc.getWidth();
        var h = dc.getHeight();
        if (rasterMode != useRaster()) {
            rasterMode = useRaster();
            cache = {};
            left = null;
        }
        var scale = zoom;
        expire(Toybox.System.getTimer());
        var inside = fix != null && covered(fix[0],fix[1]);
        if (inside) {
            centerX = fix[0];
            centerY = fix[1];
        }
        // 无定位或超出地图时保留最后一次已绘制的区域，隐藏当前位置。
        var cx = focusX==null ? centerX : focusX;
        var cy = focusY==null ? centerY : focusY;
        var ox = w/2 - cx*scale;
        var oy = h/2 - cy*scale;
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        refresh(cell(-ox/scale),cell(-oy/scale),cell((w-ox)/scale),cell((h-oy)/scale));
        paintTiles(dc,w,h,scale,ox,oy);
        dc.setPenWidth(1);
        drawScale(dc,w,h,scale);
        if (!covered(cx,cy)) {
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawText(w/2,h/2,Graphics.FONT_XTINY,"NO MAP",Graphics.TEXT_JUSTIFY_CENTER);
        }
        if ((paused || waiting) && w>=100 && h>=100) {
            dc.setColor(Graphics.COLOR_YELLOW, Graphics.COLOR_BLACK);
            dc.drawText(w/2,h/9,Graphics.FONT_XTINY,waiting ? "READY" : "PAUSED",Graphics.TEXT_JUSTIFY_CENTER);
        } else if (fix!=null && w>=150 && h>=120) {
            dc.setColor(nav.off ? Graphics.COLOR_YELLOW : Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            dc.drawText(w/2,h/9,Graphics.FONT_XTINY,nav.label(Toybox.System.getTimer()),Graphics.TEXT_JUSTIFY_CENTER);
        }
        if (focusX==null && !waiting && !paused && inside && w>=230 && h>=230 && !nav.off && !nav.uncertain && nav.progress!=null) {
            // 先完成导航查询，再进入绘图函数，避免两层局部变量同时压在字段栈上。
            var mpp=(Offline.MPP/scale).toFloat();
            if (!drawFinish(dc,w,h,mpp) || Offline.LENGTH-nav.progress>36*mpp) {
                drawAhead(dc,w,h,nav.ahead(mpp));
            }
            plan.update(nav.progress);
            plan.draw(dc,(Toybox.System.getTimer()/4000)%4);
        }
        if (inside) {
            // 限制远处定位的绘图坐标，圆屏边缘由系统裁剪。
            var dx = (centerX-cx)*scale;
            var dy = (centerY-cy)*scale;
            if (dx.abs()<=w/2 && dy.abs()<=h/2) {
                dc.setColor(Graphics.COLOR_RED, Graphics.COLOR_BLACK);
                dc.fillCircle((w/2+dx).toNumber(), (h/2+dy).toNumber(), 5);
            }
        } else {
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
            var status = fix!=null ? "OUT" : (stale ? "GPS STALE" : "NO GPS");
            dc.drawText(w/2, h/4, Graphics.FONT_XTINY, status, Graphics.TEXT_JUSTIFY_CENTER);
        }
    }
}
