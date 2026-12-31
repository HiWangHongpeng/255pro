import Toybox.Application;
import Toybox.Graphics;
import Toybox.Test;
import Toybox.System;

// 测试入口仅在断网模拟器编译，不加载地图和定位。
class FieldApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new TrialField()]; }
}

class TrialField extends Toybox.WatchUi.DataField {
    function initialize() { DataField.initialize(); }
    function compute(info) {}
    function onUpdate(dc) {}
}

(:test)
function profileTest(logger) {
    var plan = new ClimbPlan();
    var expected = Trial.expected() as Toybox.Lang.Array;
    var last = Offline.ASCENT;
    var buffer = Graphics.createBufferedBitmap({:width=>260,:height=>260});
    var dc = buffer.get().getDc();
    Test.assert(!Offline.LOW_RELIEF);
    for (var i=0;i<=Offline.STEPS;i++) {
        plan.update(i.toFloat()/Offline.STEPS*Offline.LENGTH);
        Test.assert(plan.remaining<=last && plan.remaining>=0);
        Test.assertEqual(i/128,plan.page);
        last=plan.remaining;
    }
    Test.assertEqual(0,last);
    for (var j=0;j<plan.hills.size();j+=5) {
        plan.update(plan.hills[j]);
        Test.assertEqual(j,plan.active);
        for (var phase=0;phase<4;phase++) { plan.draw(dc,phase); }
        plan.update(plan.hills[j+1]);
        Test.assert(plan.active!=j);
    }
    for (var k=0;k<4;k++) {
        plan.update(Offline.LENGTH*k/4.0);
        System.println("QUARTER "+k+" "+plan.line(0));
        Test.assertEqual(expected[k],plan.remaining);
    }
    System.println("HILLS n="+(plan.hills.size()/5)+" samples="+(Offline.STEPS+1));
    return true;
}
