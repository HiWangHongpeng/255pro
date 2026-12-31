import Toybox.Application;
import Toybox.Activity;
import Toybox.Graphics;
import Toybox.Math;
import Toybox.Position;
import Toybox.System;
import Toybox.WatchUi;

// 自由测试模式。只读原厂活动位置与计时，不创建、停止或写入任何活动。
class FieldApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new CityField()]; }
}

class CityField extends WatchUi.DataField {
    var valid = false;
    var failed = false;
    var paused = false;
    var waiting = true;
    var cx = 0;
    var cy = 0;
    var seconds = 0;
    var high = 0;
    var samples = 0;
    var last = 0;
    var trail as Toybox.Lang.Array = new [120];
    var detail = false;
    var head = 0;
    var count = 0;
    var cache as Toybox.Lang.Dictionary = {};
    var left = null;
    var top = null;
    var right = null;
    var bottom = null;

    function initialize() {
        DataField.initialize();
        preview();
    }

    function preview() {
        // 尚未定位时预览北京中轴，不绘制定位点。
        position(116.39747d,39.90872d);
    }

    function position(lon,lat) {
        // 外层与内层具有各自的绝对原点。预留半屏，另设缓冲防止边缘反复切换。
        var x=Math.floor(((lon-Beijing.LEFT)*Beijing.DETAIL_X+0.5).toFloat()).toNumber();
        var y=Math.floor(((Beijing.TOP-lat)*Beijing.DETAIL_Y+0.5).toFloat()).toNumber();
        var edge=detail ? 131 : 155;
        var useDetail=x>=edge && y>=edge && x<Beijing.WIDTH-edge && y<Beijing.HEIGHT-edge;
        if (useDetail!=detail) {
            clearCache();
            head=0;
            count=0;
            detail=useDetail;
        }
        if (detail) {
            cx=x;
            cy=y;
        } else {
            cx=Math.floor(((lon-Beijing.WEST)*Beijing.SX+0.5).toFloat()).toNumber();
            cy=Math.floor(((Beijing.NORTH-lat)*Beijing.SY+0.5).toFloat()).toNumber();
        }
    }

    function onTimerStart() as Void { waiting=false; paused=false; }
    function onTimerResume() as Void { waiting=false; paused=false; }
    function onTimerPause() as Void { paused=true; }
    function onTimerStop() as Void { paused=true; }
    function onTimerReset() as Void {
        failed=false; paused=false; waiting=true; valid=false;
        head=0; count=0; last=0; high=0; samples=0; seconds=0;
        clearCache();
        preview();
    }

    function clearCache() {
        cache={}; left=null; top=null; right=null; bottom=null;
    }

    function compute(info) {
        if (info.timerTime!=null) { seconds=(info.timerTime/1000).toNumber(); }
        if (failed) { return; }
        valid=false;
        try {
            if (info.timerState==Activity.TIMER_STATE_OFF) {
                waiting=true; paused=false; head=0; count=0;
            } else if (info.timerState==Activity.TIMER_STATE_ON) {
                paused=false; waiting=false;
            } else if (info.timerState==Activity.TIMER_STATE_PAUSED ||
                    info.timerState==Activity.TIMER_STATE_STOPPED) {
                paused=true;
            }
            if (info.currentLocation==null || info.currentLocationAccuracy==Position.QUALITY_NOT_AVAILABLE ||
                    info.currentLocationAccuracy==Position.QUALITY_LAST_KNOWN) { return; }
            var ll=info.currentLocation.toDegrees();
            position(ll[1],ll[0]);
            last=System.getTimer();
            valid=true;
            if (waiting || paused || cx<0 || cy<0 || cx>=Beijing.COLS*Beijing.SIZE || cy>=Beijing.ROWS*Beijing.SIZE) { return; }
            // 仅存最近 120 个不同像素，以点显示，跳点和暂停之间不连线。
            var code=cy*32768+cx;
            if (count==0 || trail[(head+119)%120]!=code) {
                trail[head]=code;
                head=(head+1)%120;
                if (count<120) { count++; }
            }
        } catch (e) { failed=true; clearCache(); }
    }

    function cell(v) { return Math.floor(v.toFloat()/Beijing.SIZE).toNumber(); }

    function refresh(l,t,r,b) {
        if (left==l && top==t && right==r && bottom==b) { return; }
        var keys=cache.keys();
        for (var i=0; i<keys.size(); i++) {
            var k=keys[i];
            var col=k%Beijing.COLS;
            var row=(k/Beijing.COLS).toNumber();
            if (col<l || col>r || row<t || row>b) { cache.remove(k); }
        }
        for (var y=t; y<=b; y++) {
            for (var x=l; x<=r; x++) {
                if (x<0 || y<0 || x>=Beijing.COLS || y>=Beijing.ROWS) { continue; }
                var key=y*Beijing.COLS+x;
                if (cache.hasKey(key)) { continue; }
                var res=Beijing.tile(detail ? key+Beijing.OFFSET : key);
                if (res!=null) {
                    var bitmap=WatchUi.loadResource(res);
                    cache[key]=bitmap;
                }
            }
        }
        left=l; top=t; right=r; bottom=b;
    }

    function background(dc,w,h) {
        var sx=cx-w/2;
        var sy=cy-h/2;
        refresh(cell(sx),cell(sy),cell(sx+w-1),cell(sy+h-1));
        var keys=cache.keys();
        for (var i=0; i<keys.size(); i++) {
            var key=keys[i];
            dc.drawBitmap((key%Beijing.COLS)*Beijing.SIZE-sx,
                          (key/Beijing.COLS).toNumber()*Beijing.SIZE-sy,cache[key]);
        }
        return cx>=0 && cy>=0 && cx<Beijing.SIZE*Beijing.COLS && cy<Beijing.SIZE*Beijing.ROWS &&
               cache.hasKey(cell(cy)*Beijing.COLS+cell(cx));
    }

    function text(dc,x,y,s,color) {
        var font=Graphics.FONT_XTINY;
        var wide=dc.getTextWidthInPixels(s,font);
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle(x-wide/2-4,y-1,wide+8,Graphics.getFontHeight(font)+2);
        dc.setColor(color,Graphics.COLOR_BLACK);
        dc.drawText(x,y,font,s,Graphics.TEXT_JUSTIFY_CENTER);
    }

    function clockText() {
        return (seconds/3600).format("%02d")+":"+((seconds/60)%60).format("%02d")+":"+(seconds%60).format("%02d");
    }

    function display(dc,w,h) {
        var covered=background(dc,w,h);
        var x=w/2;
        var y=h/2;
        if (valid && System.getTimer()-last>=5000) { valid=false; }
        if (covered && !waiting) {
            dc.setColor(0x00FFFF,Graphics.COLOR_BLACK);
            for (var i=0; i<count; i++) {
                var p=trail[i];
                dc.fillCircle(x+(p%32768)-cx,y+(p/32768).toNumber()-cy,2);
            }
        }
        if (covered && valid) {
            dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
            dc.fillCircle(x,y,7);
            dc.setColor(Graphics.COLOR_RED,Graphics.COLOR_BLACK);
            dc.fillCircle(x,y,5);
        }
        var state=!covered ? "OUTSIDE BJ" : (waiting ? "READY" : (!valid ? "NO GPS" : (paused ? "PAUSED" : clockText())));
        text(dc,x,h/10,state,(waiting || paused || !valid || !covered) ? Graphics.COLOR_YELLOW : Graphics.COLOR_WHITE);
        if (w<230 || h<230) { return; }
        if (!valid && waiting) { text(dc,x,52,"BJ PREVIEW",Graphics.COLOR_WHITE); }
        if (!valid && !waiting && paused) { text(dc,x,52,"PAUSED",Graphics.COLOR_YELLOW); }
        if (paused) { text(dc,x,y+30,"RAM "+high+" B",Graphics.COLOR_WHITE); }
        var bar=detail ? 50 : (500.0/Beijing.MPP+0.5).toNumber();
        text(dc,x,h-58,detail ? "N    200m" : "N    500m",Graphics.COLOR_WHITE);
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle(x-bar/2-4,h-38,bar+8,11);
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.drawLine(x-bar/2,h-32,x-bar/2+bar,h-32);
        dc.drawLine(x-bar/2,h-36,x-bar/2,h-32);
        dc.drawLine(x-bar/2+bar,h-36,x-bar/2+bar,h-32);
    }

    function onUpdate(dc) {
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.clear();
        var w=dc.getWidth();
        var h=dc.getHeight();
        if (!failed) {
            try {
                display(dc,w,h);
                var used=System.getSystemStats().usedMemory;
                if (used!=null && used>high) { high=used; }
                samples++;
                return;
            } catch (e) { failed=true; clearCache(); }
        }
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.clear();
        text(dc,w/2,h/2-28,"MAP OFF",Graphics.COLOR_YELLOW);
        text(dc,w/2,h/2,clockText(),Graphics.COLOR_WHITE);
    }
}
