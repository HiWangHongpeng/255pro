import Toybox.Math;
import Toybox.WatchUi;

class Navigation {
    var matched;
    var backX;
    var backY;
    var key;
    var lines as Toybox.Lang.Array = [];
    var progress;
    var recentPeak;
    var previousX;
    var previousY;
    var off = false;
    var since;
    var last;
    var returned;
    var uncertain = true;
    var distance;
    var recovered;
    var lost = false;

    function missing() {
        recentPeak = null;
        lost = last != null;
        since = null;
        returned = null;
        recovered = null;
        uncertain = true;
    }

    function alert(d,now) {
        if ((!off && d>50) || (off && d<=25)) {
            if (since==null) { since=now; }
            if (now-since >= (off ? 10000 : 15000)) {
                off = !off;
                returned = off ? null : now;
                since = null;
            }
        } else {
            since = null;
        }
    }

    function update(x,y,now) {
        var id = Math.floor(y/256.0).toNumber()*10000+Math.floor(x/256.0).toNumber();
        if (key!=id) {
            var resource = Offline.navigation(id);
            lines = resource!=null ? WatchUi.loadResource(resource) : [];
            key=id;
        }
        matchPoint(x,y,now);
    }

    function matchPoint(x,y,now) {
        if (last!=null && now-last>=5000) { missing(); }
        if (lost) { recovered=now; lost=false; }
        var prior = matched!=null && now-matched<60000;
        last=now;
        // 近距离折返时，连续噪声可能让进度沿来路倒退。参考值随时间衰减。
        var reference = prior && recentPeak!=null ? recentPeak-(now-matched)*0.0003 : null;
        var expected = 0.0;
        if (prior) {
            var mx=x-previousX;
            var my=y-previousY;
            expected=Math.sqrt(mx*mx+my*my);
        }
        var best=1000000.0;
        var nearest=1000000.0;
        var along=0.0;
        var ambiguous=false;
        for (var i=0; i<lines.size(); i+=6) {
            var ax=x-lines[i];
            var ay=y-lines[i+1];
            var dx=lines[i+2].toFloat();
            var dy=lines[i+3].toFloat();
            var t=(ax*dx+ay*dy)/(dx*dx+dy*dy);
            if (t<0) { t=0; }
            if (t>1) { t=1; }
            ax-=t*dx;
            ay-=t*dy;
            var d=Math.sqrt(ax*ax+ay*ay);
            if (d<nearest) { nearest=d; backX=-ax; backY=-ay; }
            var at=lines[i+4]+t*lines[i+5];
            // 对重叠路段优先选择与上次进度和本次位移一致的分支。
            var cost=d;
            if (prior) {
                var penalty=(at-progress-expected).abs()*0.15;
                // 容忍 3 米抖动，额外代价封顶 10 米，允许实际往回走。
                if (reference!=null && reference-at>3) {
                    var retreat = reference-at-3;
                    penalty += retreat>10 ? 10 : retreat;
                }
                cost += penalty>20 ? 20 : penalty;
            } else if (progress==null && at<=25) {
                cost-=8;
            }
            var tie=(cost-best).abs()<5 && (at-along).abs()>150;
            if (cost<best) {
                ambiguous=tie || (ambiguous && best-cost<5);
                best=cost;
                along=at;
            } else if (tie) {
                ambiguous=true;
            }
        }
        distance=nearest;
        alert(nearest,now);
        uncertain=ambiguous || nearest>50;
        if (!uncertain) {
            recentPeak=reference!=null && reference>along ? reference : along;
            matched=now;
            progress=along;
            previousX=x;
            previousY=y;
        }
    }

    function label(now) {
        if (off) {
            if (distance>79 || distance<=25) { return "OFF ROUTE"; }
            var direction="";
            if (backY.abs()>distance*0.383) { direction=backY>0 ? "S" : "N"; }
            if (backX.abs()>distance*0.383) { direction+=backX>0 ? "E" : "W"; }
            return "OFF "+distance.toNumber().toString()+"m "+direction;
        }
        if (returned!=null && now-returned<5000) { return "ON ROUTE"; }
        if (recovered!=null && now-recovered<3000) { return "GPS OK"; }
        if (uncertain || progress==null) { return "ROUTE ?"; }
        var pct=(100*progress/Offline.LENGTH).toNumber();
        return pct.toString()+"% "+((Offline.LENGTH-progress)/1000.0).format("%.1f")+"km";
    }
}
