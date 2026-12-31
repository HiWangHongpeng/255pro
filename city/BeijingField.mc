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
    var seconds = null;
    var high = 0;
    var last = 0;
    var trail as Toybox.Lang.Array = new [120];
    var detail = false;
    var baseOnly = false;
    var partial = false;
    // 同一定位的两套像素坐标，增强图缺块时当帧即可切换。
    var baseX = 0;
    var baseY = 0;
    var head = 0;
    var count = 0;
    var cache as Toybox.Lang.Dictionary = {};
    var left = null;
    var top = null;
    var right = null;
    var bottom = null;

    function initialize() {
        DataField.initialize();
        resetView();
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
        baseX=Math.floor(((lon-Beijing.WEST)*Beijing.SX+0.5).toFloat()).toNumber();
        baseY=Math.floor(((Beijing.NORTH-lat)*Beijing.SY+0.5).toFloat()).toNumber();
        var useDetail=!baseOnly && x>=edge && y>=edge && x<Beijing.WIDTH-edge && y<Beijing.HEIGHT-edge;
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
            cx=baseX;
            cy=baseY;
        }
    }

    function onTimerStart() as Void { waiting=false; paused=false; }
    function onTimerResume() as Void { waiting=false; paused=false; }
    function onTimerPause() as Void { paused=true; }
    function onTimerStop() as Void { paused=true; }
    function onTimerReset() as Void { resetView(); }

    function resetView() {
        failed=false; paused=false; waiting=true; valid=false;
        head=0; count=0; last=0; high=0; seconds=null;
        detail=false; baseOnly=false;
        clearCache();
        try { preview(); } catch (e) { disableMap(); }
    }

    function disableMap() {
        failed=true; valid=false; head=0; count=0;
        clearCache();
    }

    function clearCache() {
        partial=false;
        cache={}; left=null; top=null; right=null; bottom=null;
    }

    function compute(info) {
        var timer=info.timerTime;
        seconds=timer==null ? null : (timer/1000).toNumber();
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
            // 北京四米网格的横纵坐标均可能超过 32767，各保留 16 位。
            var code=(cy<<16)|cx;
            if (count==0 || trail[(head+119)%120]!=code) {
                trail[head]=code;
                head=(head+1)%120;
                if (count<120) { count++; }
            }
        } catch (e) { disableMap(); }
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
        partial=false;
        for (var y=t; y<=b; y++) {
            for (var x=l; x<=r; x++) {
                if (x<0 || y<0 || x>=Beijing.COLS || y>=Beijing.ROWS) { partial=true; continue; }
                var key=y*Beijing.COLS+x;
                if (cache.hasKey(key)) { continue; }
                var res=readTile(detail ? key+Beijing.OFFSET : key);
                if (res==null) { partial=true; continue; }
                cache[key]=res;
            }
        }
        left=l; top=t; right=r; bottom=b;
    }

    // 两种制图方案共用定位、缓存、异常和计时逻辑。
    function readTile(key) {
        var resource=Beijing.tile(key);
        return resource==null ? null : WatchUi.loadResource(resource);
    }

    function paintTile(dc,tile,x,y) {
        dc.drawBitmap(x,y,tile);
    }

    function fineScale() { return detail || Beijing.MPP==4; }

    function loadView(w,h) {
        var sx=cx-w/2;
        var sy=cy-h/2;
        refresh(cell(sx),cell(sy),cell(sx+w-1),cell(sy+h-1));
    }

    function background(dc,w,h) {
        // 先完成整屏资源加载，再绘制。任一增强块缺失时不混用两种比例尺。
        if (detail) {
            try { loadView(w,h); } catch (e) { partial=true; }
            if (partial) {
                clearCache();
                detail=false; baseOnly=true; head=0; count=0;
                cx=baseX; cy=baseY;
            }
        }
        if (!detail) { loadView(w,h); }
        if (cx<0 || cy<0 || cx>=Beijing.SIZE*Beijing.COLS || cy>=Beijing.SIZE*Beijing.ROWS ||
                !cache.hasKey(cell(cy)*Beijing.COLS+cell(cx))) { return false; }
        var sx=cx-w/2;
        var sy=cy-h/2;
        var keys=cache.keys();
        for (var i=0; i<keys.size(); i++) {
            var key=keys[i];
            paintTile(dc,cache[key],(key%Beijing.COLS)*Beijing.SIZE-sx,
                      (key/Beijing.COLS).toNumber()*Beijing.SIZE-sy);
        }
        return true;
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
        if (seconds==null) { return "--:--:--"; }
        return (seconds/3600).format("%02d")+":"+((seconds/60)%60).format("%02d")+":"+(seconds%60).format("%02d");
    }

    function display(dc,w,h) {
        var covered=background(dc,w,h);
        var x=w/2;
        var y=h/2;
        if (valid && System.getTimer()-last>=5000) { valid=false; }
        if (!covered) {
            // 即便旁边还有地图，中心无底图时也不叠加定位、轨迹或比例尺。
            head=0; count=0;
            var outside=cx<0 || cy<0 || cx>=Beijing.SIZE*Beijing.COLS || cy>=Beijing.SIZE*Beijing.ROWS;
            text(dc,x,y-28,outside ? "OUTSIDE BJ" : "NO MAP",Graphics.COLOR_YELLOW);
            text(dc,x,y,clockText(),Graphics.COLOR_WHITE);
            return;
        }
        if (!waiting) {
            dc.setColor(0x00FFFF,Graphics.COLOR_BLACK);
            for (var i=0; i<count; i++) {
                var p=trail[i];
                dc.fillCircle(x+(p&0xffff)-cx,y+((p>>16)&0xffff)-cy,2);
            }
        }
        if (valid) {
            dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
            dc.fillCircle(x,y,7);
            dc.setColor(Graphics.COLOR_RED,Graphics.COLOR_BLACK);
            dc.fillCircle(x,y,5);
        }
        var state=waiting ? "READY" : (!valid ? "NO GPS" : (paused ? "PAUSED" : clockText()));
        var note=partial ? "MAP EDGE" : (baseOnly ? "BASE MAP" : null);
        var small=w<230 || h<230;
        if (small && note!=null && valid) { state=note; }
        text(dc,x,h/10,state,(waiting || paused || !valid || (small && note!=null)) ? Graphics.COLOR_YELLOW : Graphics.COLOR_WHITE);
        if (small) { return; }
        if (!valid && waiting) { text(dc,x,52,"BJ PREVIEW",Graphics.COLOR_WHITE); }
        else if (note!=null) { text(dc,x,52,note,Graphics.COLOR_YELLOW); }
        else if (!valid && paused) { text(dc,x,52,"PAUSED",Graphics.COLOR_YELLOW); }
        if (paused) { text(dc,x,y+30,"RAM "+high+" B",Graphics.COLOR_WHITE); }
        var fine=fineScale();
        var bar=fine ? 50 : (500.0/Beijing.MPP+0.5).toNumber();
        var scale=detail && Beijing.MPP==4 ? "N    100m" : (fine ? "N    200m" : "N    500m");
        text(dc,x,h-58,scale,Graphics.COLOR_WHITE);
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
                return;
            } catch (e) { disableMap(); }
        }
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.clear();
        text(dc,w/2,h/2-28,"MAP OFF",Graphics.COLOR_YELLOW);
        text(dc,w/2,h/2,clockText(),Graphics.COLOR_WHITE);
    }
}
