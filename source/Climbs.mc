import Toybox.Graphics;
import Toybox.WatchUi;

class ClimbPlan {
    var pages as Toybox.Lang.Array;
    var hills as Toybox.Lang.Array;
    var graph as Toybox.Lang.Array;
    var values as Toybox.Lang.Array = [];
    var page = -1;
    var remaining;
    var grade;
    var active = -1;
    var nextHill = -1;
    var pos;

    function initialize() {
        pages = Offline.slopes();
        hills = Offline.hills();
        graph = Offline.profile();
    }

    function update(meters) {
        pos = meters;
        var sample = (meters.toFloat()/Offline.LENGTH*Offline.STEPS+0.5).toNumber();
        if (sample>Offline.STEPS) { sample=Offline.STEPS; }
        var block = sample/128;
        if (block!=page) {
            values = WatchUi.loadResource(pages[block]) as Toybox.Lang.Array;
            page = block;
        }
        var code = values[sample%128];
        remaining = code/1000;
        grade = code%1000-500;
        active = -1;
        nextHill = -1;
        for (var i=0; i<hills.size(); i+=5) {
            if (meters<hills[i]) { nextHill=i; break; }
            if (meters<hills[i+1]) { active=i; }
        }
    }

    function line(phase) {
        if (Offline.LOW_RELIEF) { return "LOW RELIEF"; }
        if (active>=0 && phase==1) {
            var pct = ((pos-hills[active])*100/(hills[active+1]-hills[active])).toNumber();
            var left = remaining-hills[active+2];
            return "L"+hills[active+4]+" "+pct+"% +"+(left>0 ? left : 0)+"m";
        }
        if (active>=0 && phase==2) {
            return "AVG "+hills[active+3]+"% NOW "+grade+"%";
        }
        if (phase==3 && nextHill>=0) {
            return "NEXT "+((hills[nextHill]-pos)/1000.0).format("%.2f")+"km";
        }
        return "UP "+remaining+"m "+grade+"%";
    }

    function draw(dc,phase) {
        var mid = dc.getWidth()/2;
        var bottom = dc.getHeight()*72/100;
        var left = mid-80;
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle(left-2,bottom-26,165,29);
        dc.setColor(Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
        dc.drawText(mid,dc.getHeight()/5,Graphics.FONT_XTINY,line(phase),Graphics.TEXT_JUSTIFY_CENTER);
        var marker = (pos.toFloat()/Offline.LENGTH*160).toNumber();
        for (var i=0; i<80; i++) {
            if (i==0 || i==marker/2) {
                dc.setColor(i<marker/2 ? Graphics.COLOR_GREEN : Graphics.COLOR_WHITE,Graphics.COLOR_BLACK);
            }
            dc.drawLine(left+i*2,bottom-graph[i]*23/100,left+i*2+2,bottom-graph[i+1]*23/100);
        }
        dc.setColor(Graphics.COLOR_YELLOW,Graphics.COLOR_BLACK);
        dc.drawLine(left+marker,bottom-25,left+marker,bottom+1);
    }
}
