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
    var trial as Toybox.Lang.Array or Null;

    function missing() {
        trial = null;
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

    // 超过一分钟未确认进度时，不再按旧里程给所有分支打分。
    // 仅在几何位置有歧义时，用旧里程排除相距很远的圈次，再观察一段前进。
    function rejoin(x,y,now) {
        var reach=30+(now-matched)*0.006;
        var low=null;
        var high=null;
        var pick=null;
        var best=distance+5;
        for (var i=0; i<lines.size(); i+=6) {
            var ax=x-lines[i];
            var ay=y-lines[i+1];
            var dx=lines[i+2].toFloat();
            var dy=lines[i+3].toFloat();
            var t=projection(ax,ay,dx,dy);
            var at=lines[i+4]+t*lines[i+5];
            if ((at-progress).abs()>reach) { continue; }
            ax-=t*dx;
            ay-=t*dy;
            var d=Math.sqrt(ax*ax+ay*ay);
            if (d>=distance+5 || d>10) { continue; }
            if (low==null || at<low) { low=at; }
            if (high==null || at>high) { high=at; }
            if (d<best) { best=d; pick=at; }
        }
        if (pick==null || high-low>150) {
            trial=null;
            return null;
        }
        return followTrial(x,y,now,pick,false);
    }

    // 重叠分支与远处重新入线分别观察，禁止拼接两种候选的移动距离。
    function followTrial(x,y,now,pick,far) {
        var a=trial;
        if (a==null || a[7]!=far || now-a[0]>30000 || (pick-a[5]).abs()>6+(now-a[4])*0.008) {
            trial=[now,x,y,pick,now,pick,1,far];
            return null;
        }
        if (now<=a[4]) { return null; }
        a[4]=now;
        a[5]=pick;
        a[6]++;
        var advance=pick-a[3];
        if (a[6]<4 || now-a[0]<3000 || advance<20) { return null; }
        var mx=x-a[1];
        var my=y-a[2];
        var move=Math.sqrt(mx*mx+my*my);
        if (move<20 || advance<0.8*move || advance>1.35*move) { return null; }
        return pick;
    }

    // 单独计算直线位移，让局部变量在逐线段投影前退出字段调用栈。
    function displacement(x,y) {
        if (matched==null) { return 0.0; }
        var mx=x-previousX;
        var my=y-previousY;
        return Math.sqrt(mx*mx+my*my);
    }

    function matchPoint(x,y,now) {
        if (last!=null && now-last>=5000) { missing(); }
        if (lost) { recovered=now; lost=false; }
        var prior = matched!=null && now-matched<60000;
        last=now;
        // 近距离折返时，连续噪声可能让进度沿来路倒退。参考值随时间衰减。
        var reference = prior && recentPeak!=null ? recentPeak-(now-matched)*0.0003 : null;
        var expected=displacement(x,y);
        var best=1000000.0;
        distance=1000000.0;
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
            if (d<distance) { distance=d; backX=-ax; backY=-ay; }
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
        if (ambiguous && distance<=10 && !prior && matched!=null && now-matched<=300000) {
            var confirmed=rejoin(x,y,now);
            if (confirmed!=null) {
                along=confirmed;
                ambiguous=false;
                trial=null;
            }
        } else if (ambiguous) {
            trial=null;
        }
        // 一分钟后离旧点超过 80 米也可能只是漂移。不能只凭静止位置切换圈次。
        if (matched!=null && !ambiguous && distance<=50) {
            var jump=(along-progress).abs();
            if (jump>150 && jump>expected+30+(now-matched)*0.006) {
                // 实际抄近路时，允许沿清晰的新路段持续前进后重新入线。
                var canRejoin=!prior && expected>80 && distance<=10;
                if (!canRejoin) { trial=null; }
                if (!canRejoin || followTrial(x,y,now,along,true)==null) {
                    uncertain=true;
                    since=null;
                    returned=null;
                    return;
                }
            }
        }
        if (!ambiguous) { trial=null; }
        uncertain=ambiguous || distance>50;
        alert(distance,now);
        // 刚返回又离开、或进入重合路段时，不继续显示先前的成功提示。
        if (distance>25 || uncertain) { returned=null; }
        if (!uncertain) {
            recentPeak=reference!=null && reference>along ? reference : along;
            matched=now;
            progress=along;
            previousX=x;
            previousY=y;
        }
    }

    // 单页按 GPX 里程排列。同一位置可能经过多次，按里程而非空间距离选段。
    // 前方线段不在当前页时留空，避免额外加载以及在缺段处做直线外推。
    function pointAt(meters) as Toybox.Lang.Array or Null {
        var lo=0;
        var hi=lines.size()/6;
        while (lo<hi) {
            var mid=(lo+hi)/2;
            if (lines[mid*6+4]<=meters) { lo=mid+1; }
            else { hi=mid; }
        }
        if (lo==0) { return null; }
        var i=(lo-1)*6;
        var span=lines[i+5];
        var delta=meters-lines[i+4];
        if (span<=0 || delta>span) { return null; }
        var t=delta*1.0/span;
        return [lines[i]+t*lines[i+2],lines[i+1]+t*lines[i+3]];
    }

    // 取前方 18 像素处的路线方向。只标记路线，不表示腕表朝向或直线可达。
    function ahead(mpp) as Toybox.Lang.Array or Null {
        if (uncertain || off || progress==null || previousX==null) { return null; }
        var tip=pointAt(progress+18*mpp);
        if (tip==null) { return null; }
        var tail=pointAt(progress+12*mpp);
        if (tail==null) { return null; }
        var x=(tip[0]-previousX)/mpp;
        var y=(tip[1]-previousY)/mpp;
        var dx=(tip[0]-tail[0])/mpp;
        var dy=(tip[1]-tail[1])/mpp;
        var radius=x*x+y*y;
        var span=dx*dx+dy*dy;
        // 回头弯、定位漂离或过度压缩时不画。保护红点与下方海拔图。
        if (radius<196 || radius>576 || span<16 || span>64 || dx*x+dy*y<=0) { return null; }
        var scale=6.0/Math.sqrt(span);
        return [x,y,dx*scale,dy*scale];
    }

    // 只提示接近 GPX 末点。环线起点可能就在同一位置，还需匹配到最后一段。
    function finalLeg() {
        return !off && !uncertain && progress!=null && previousX!=null &&
            progress>=Offline.LENGTH*0.75 && Offline.LENGTH-progress<=250;
    }

    function remainingText() {
        var remaining=Offline.LENGTH-progress;
        if (remaining<=20 && finalLeg()) {
            var x=previousX-Offline.END_X;
            var y=previousY-Offline.END_Y;
            return x*x+y*y<=400 ? "NEAR END" : "END ?";
        }
        var pct=(100*progress/Offline.LENGTH).toNumber();
        var prefix=pct.toString()+"% ";
        if (remaining<1000) {
            return prefix+(Math.ceil(remaining/10.0).toNumber()*10).toString()+"m";
        }
        return prefix+(remaining/1000.0).format("%.1f")+"km";
    }

    function label(now) {
        if (off) {
            if (distance<=25 && uncertain) { return "ROUTE ?"; }
            if (distance>=251 || distance<=25) { return "OFF ROUTE"; }
            var direction="";
            if (backY.abs()>distance*0.383) { direction=backY>0 ? "S" : "N"; }
            if (backX.abs()>distance*0.383) { direction+=backX>0 ? "E" : "W"; }
            return "OFF "+distance.toNumber().toString()+"m "+direction;
        }
        if (returned!=null && now-returned<5000) { return "ON ROUTE"; }
        if (recovered!=null && now-recovered<3000) { return "GPS OK"; }
        if (uncertain || progress==null) { return "ROUTE ?"; }
        return remainingText();
    }
}
