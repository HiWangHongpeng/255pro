import Toybox.Activity;
import Toybox.FitContributor;
import Toybox.System;

// 只用于断网模拟器诊断。由原厂活动决定 FIT 写入时刻，不创建或控制活动。
class CounterApp extends FieldApp {
    function initialize() { FieldApp.initialize(); }
    function getInitialView() { return [new CounterField()]; }
}

class CounterField extends ProbeField {
    var fixes = 0;
    var snapshot = null;
    var total = null;

    function initialize() {
        ProbeField.initialize();
        try {
            snapshot = createField("fr255_fixes",0,FitContributor.DATA_TYPE_UINT32,
                {:mesgType=>FitContributor.MESG_TYPE_RECORD,:units=>"count"});
            total = createField("fr255_total",1,FitContributor.DATA_TYPE_UINT32,
                {:mesgType=>FitContributor.MESG_TYPE_SESSION,:units=>"count"});
            publishCount();
        } catch (e) {
            disableCount();
        }
    }

    function disableCount() {
        snapshot = null;
        total = null;
        System.println("ERROR: FIT COUNTER OFF");
    }

    function publishCount() {
        if (snapshot==null || total==null) { return; }
        try {
            snapshot.setData(fixes);
            total.setData(fixes);
            System.println("COUNT60,"+seq+","+fixes);
        } catch (e) {
            disableCount();
        }
    }

    function onTimerReset() as Void {
        ProbeField.onTimerReset();
        fixes = 0;
        publishCount();
    }

    function compute(info) {
        ProbeField.compute(info);
        if (info.timerState==Activity.TIMER_STATE_ON && chart!=null && chart.fix!=null &&
                !chart.waiting && !chart.paused) {
            fixes++;
            publishCount();
        }
    }
}
