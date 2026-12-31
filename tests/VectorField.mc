// 仅用于隔离模拟器的超时复现，禁止作为真机地图构建。
import Toybox.Lang;
import Toybox.WatchUi;
import Toybox.StringUtil;
import Toybox.Graphics;

class VectorFieldApp extends FieldApp {
    function initialize() { FieldApp.initialize(); }
    function getInitialView() { return [new VectorField()]; }
}

class VectorField extends CityField {
    var colors as Lang.Array=[0,0x005500,0x0055AA,0xAA5500,0x00AA55,0xAAAAAA,0xFFFFFF,0xFFAA00];

    function initialize() { CityField.initialize(); }

    function fineScale() { return true; }

    function readTile(key) {
        var page=Beijing.tile(key) as Lang.Array or Null;
        if (page==null) { return null; }
        var group=WatchUi.loadResource(page[0]) as Lang.Array;
        if (page[1]>=group.size()) { return null; }
        var item=group[page[1]] as Lang.String;
        if (item.equals("-")) { return new [0]b; }
        return bytesOf(item);
    }

    function bytesOf(item) {
        return StringUtil.convertEncodedString(item,{
            :fromRepresentation=>StringUtil.REPRESENTATION_STRING_BASE64,
            :toRepresentation=>StringUtil.REPRESENTATION_BYTE_ARRAY
        }) as Lang.ByteArray;
    }

    function paintTile(dc,tile,x,y) {
        var data=tile as Lang.ByteArray;
        var length=data.size();
        var endX=dc.getWidth()-x;
        var endY=dc.getHeight()-y;
        var last=0;
        var i=0;
        while (i<length) {
            var kind=data[i];
            var stop=i+6+2*data[i+1];
            if (data[i+2]>=endX || data[i+3]>=endY || data[i+4]< -x || data[i+5]< -y) {
                i=stop;
                continue;
            }
            if (kind!=last) {
                dc.setColor(colors[kind],Graphics.COLOR_BLACK);
                dc.setPenWidth(kind>=6 ? 2 : 1);
                last=kind;
            }
            i+=6;
            var a=x+data[i];
            var b=y+data[i+1];
            i+=2;
            while (i<stop) {
                var c=x+data[i];
                var d=y+data[i+1];
                dc.drawLine(a,b,c,d);
                a=c; b=d; i+=2;
            }
        }
        dc.setPenWidth(1);
    }
}
