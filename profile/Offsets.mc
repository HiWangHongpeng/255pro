import Toybox.System;

// 仅用于合成 GPX 模拟器复核。地图相对位置与已知地图组合后可还原坐标。
class OffsetsApp extends ProbeApp {
    function initialize() { ProbeApp.initialize(); }
    function getInitialView() { return [new OffsetsField()]; }
}

class OffsetsField extends ProbeField {
    function initialize() { ProbeField.initialize(); }

    function compute(info) {
        ProbeField.compute(info);
        if (chart!=null && chart.fix!=null) {
            var x = (chart.fix[0]-128)*Offline.MPP;
            var y = (chart.fix[1]-128)*Offline.MPP;
            System.println("XY33,"+seq+","+Toybox.Math.round(x*10).toNumber()+","+
                Toybox.Math.round(y*10).toNumber());
        }
    }
}
