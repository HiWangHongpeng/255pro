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
        var col = Math.floor(x/256.0).toNumber();
        var row = Math.floor(y/256.0).toNumber();
        var id = row*10000+col;
        if (key!=id) {
            var resource = Offline.navigation(id);
            lines = resource!=null ? WatchUi.loadResource(resource) : [];
            key=id;
        }
        matchPoint(x,y,now);
        // 当前页已含 80 米邻域，偏航确认和解除只需本页。远处的返回提示
        // 另查邻页，不更新匹配进度、计时器或当前页缓存。
        if (off && distance>79) { findReturn(x,y,col,row); }
    }

    function projection(ax,ay,dx,dy) {
        var t=(ax*dx+ay*dy)/(dx*dx+dy*dy);
        if (t<0) { return 0.0; }
        return t>1 ? 1.0 : t;
    }

    function scanReturn(page as Toybox.Lang.Array,x,y) {
        var limit = distance<251 ? distance*distance : 251.0*251.0;
        for (var i=0; i<page.size(); i+=6) {
            var ax=x-page[i];
            var ay=y-page[i+1];
            var dx=page[i+2].toFloat();
            var dy=page[i+3].toFloat();
            var t=projection(ax,ay,dx,dy);
            ax-=t*dx;
            ay-=t*dy;
            var d2=ax*ax+ay*ay;
            if (d2<limit) {
                limit=d2;
                distance=Math.sqrt(d2);
                backX=-ax;
                backY=-ay;
            }
        }
    }

    function findReturn(x,y,col,row) {
        // 提示按整米向下取整，251 米已超出范围。半径小于一格，
        // 检查相邻八格即可。以到格子的最短距离排除不可能更近的格子。
        var u=x-col*256;
        var v=y-row*256;
        for (var j=-1; j<=1; j++) {
            var dy=j==0 ? 0.0 : (j<0 ? v : 256-v);
            for (var i=-1; i<=1; i++) {
                if (i==0 && j==0) { continue; }
                var dx=i==0 ? 0.0 : (i<0 ? u : 256-u);
                var radius=distance<251 ? distance : 251.0;
                if (dx*dx+dy*dy>=radius*radius) { continue; }
                var resource=Offline.navigation(key+j*10000+i);
                if (resource!=null) {
                    scanReturn(WatchUi.loadResource(resource) as Toybox.Lang.Array,x,y);
                }
            }
        }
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
            var t=projection(ax,ay,dx,dy);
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
            if (distance>=251 || distance<=25) { return "OFF ROUTE"; }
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
