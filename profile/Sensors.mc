import Toybox.System;

// 仅用于模拟器合成 FIT 回放，确认字段收到的传感器值。不要用于个人活动。
class SensorsApp extends FieldApp {
    function initialize() { FieldApp.initialize(); }
    function getInitialView() { return [new SensorField()]; }
}

class SensorField extends TrailField {
    function initialize() { TrailField.initialize(); }

    function compute(info) {
        TrailField.compute(info);
        if (info.currentLocation!=null) {
            System.println("SENSOR,"+System.getTimer()+","+info.currentHeartRate+","+
                           info.currentCadence+","+(chart!=null ? 1 : 0));
        }
    }
}
