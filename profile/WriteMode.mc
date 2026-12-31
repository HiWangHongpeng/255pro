import Toybox.Activity;
import Toybox.FitContributor;
import Toybox.System;

// 只在独立的断网模拟器中加载，单次活动。四组权限、程序入口和应用 ID 相同。
class WriteModeApp extends FieldApp {
    function initialize() { FieldApp.initialize(); }
    function getInitialView() { return [new WriteModeField()]; }
}

class WriteModeField extends ProbeField {
    var mode = 0; // 构建时仅在临时目录替换
    var contribution = null;
    var count = 0;

    function initialize() {
        ProbeField.initialize();
        try {
            if (mode==1 || mode==3) {
                contribution = createField("fr255_fixes",0,FitContributor.DATA_TYPE_UINT32,
                    {:mesgType=>FitContributor.MESG_TYPE_RECORD,:units=>"count"});
            } else if (mode==2) {
                contribution = createField("fr255_total",1,FitContributor.DATA_TYPE_UINT32,
                    {:mesgType=>FitContributor.MESG_TYPE_SESSION,:units=>"count"});
            }
            System.println("MODE61,0,"+mode+",0,"+(contribution==null ? "none" : "created"));
        } catch (e) {
            System.println("ERROR: FIT CREATE");
        }
    }

    function compute(info) {
        ProbeField.compute(info);
        if (info.timerState!=Activity.TIMER_STATE_ON || chart==null || chart.fix==null ||
                chart.waiting || chart.paused) { return; }
        count++;
        var action = "skip";
        if (contribution!=null && (mode==2 || mode==3)) {
            try {
                contribution.setData(count);
                action = "sent";
            } catch (e) {
                contribution = null;
                System.println("ERROR: FIT UPDATE");
            }
        }
        System.println("MODE61,"+seq+","+mode+","+count+","+action);
    }
}
