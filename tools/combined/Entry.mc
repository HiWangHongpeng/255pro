import Toybox.Application;
import Toybox.Graphics;
import Toybox.Math;
import Toybox.WatchUi;

// 导出时替换普通路线入口。按键、计时、定位和偏航振动仍由同一套字段逻辑处理。
class FieldApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new CombinedField()]; }
}

class CombinedField extends TrailField {
    function initialize() { TrailField.initialize(); }
    function makeMap() { return new CombinedMap(); }
}

class CityNavigation extends Navigation {
    function initialize() { Navigation.initialize(); }
    // 北京其他地点可以自由看图。第一次可信匹配后才开始计偏航时间。
    function alert(d,now) {
        if (progress!=null) { Navigation.alert(d,now); }
    }
    function label(now) {
        if (progress==null && (distance==null || distance>50)) { return "BJ MAP"; }
        return Navigation.label(now);
    }
}

class CombinedMap extends TrailMap {
    var base as Toybox.Lang.Dictionary = {};
    var trail as Toybox.Lang.Array = new [120];
    var head = 0;
    var count = 0;

    function initialize() { TrailMap.initialize(); }

    function resetRoute() {
        nav = new CityNavigation();
        plan = new ClimbPlan();
        head=0;
        count=0;
    }

    // 路线和北京网格以不同纬度为投影中心。经地理坐标换算，避免远距离累计偏移。
    function cityX(px) {
        return Math.floor(((Offline.LON-Beijing.WEST+(px-128)/Offline.SX)*Beijing.SX+0.5).toFloat()).toNumber();
    }
    function cityY(py) {
        return Math.floor(((Beijing.NORTH-Offline.LAT+(py-128)/Offline.SY)*Beijing.SY+0.5).toFloat()).toNumber();
    }
    function covered(px,py) {
        var x=cityX(px);
        var y=cityY(py);
        return x>=0 && y>=0 && x<Beijing.SIZE*Beijing.COLS && y<Beijing.SIZE*Beijing.ROWS &&
               Beijing.tile((y/Beijing.SIZE)*Beijing.COLS+x/Beijing.SIZE)!=null;
    }

    function locate(location as Toybox.Position.Location or Null) as Void {
        TrailMap.locate(location);
        if (waiting || paused || fix==null || !covered(fix[0],fix[1])) { return; }
        var p=(cityY(fix[1])<<16)|cityX(fix[0]);
        if (count==0 || trail[(head+119)%120]!=p) {
            trail[head]=p;
            head=(head+1)%120;
            if (count<120) { count++; }
        }
    }

    function useRaster() { return false; }
    // 路线图层透明，缺少路线段的格子仍然显示全市底图。
    function drawGap(dc,x,y,size) {}

    function drawBase(dc,w,h,cx,cy) {
        var sx=cx-w/2;
        var sy=cy-h/2;
        var next={};
        for (var row=Math.floor(sy.toFloat()/Beijing.SIZE).toNumber(); row*Beijing.SIZE<sy+h; row++) {
            for (var col=Math.floor(sx.toFloat()/Beijing.SIZE).toNumber(); col*Beijing.SIZE<sx+w; col++) {
                if (row<0 || col<0 || row>=Beijing.ROWS || col>=Beijing.COLS) { continue; }
                var key=row*Beijing.COLS+col;
                var res=Beijing.tile(key);
                if (res==null) { continue; }
                var tile=base.hasKey(key) ? base[key] : loadTile(res);
                if (tile==null) { throw new Toybox.Lang.Exception(); }
                next[key]=tile;
                dc.drawBitmap(col*Beijing.SIZE-sx,row*Beijing.SIZE-sy,tile);
            }
        }
        base=next;
        dc.setColor(0x55AAFF,Graphics.COLOR_BLACK);
        for (var i=0; i<count; i++) {
            var p=trail[i];
            var x=(p&65535)-sx;
            var y=((p>>16)&65535)-sy;
            if (x>=0 && x<w && y>=0 && y<h) { dc.fillCircle(x,y,2); }
        }
    }

    function paintTiles(dc,w,h,scale,ox,oy) {
        drawBase(dc,w,h,cityX(centerX),cityY(centerY));
        TrailMap.paintTiles(dc,w,h,scale,ox,oy);
        // 北京主干路与偏航文字均为橙色。标题下方留出黑底，避免在路口混淆提示。
        if (w>=230 && h>=230 && (fix!=null || paused || waiting)) {
            dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
            dc.fillRectangle(w/2-72,h/9,144,Graphics.getFontHeight(Graphics.FONT_XTINY));
        }
    }
}
