import Toybox.Application;

class FieldApp extends Application.AppBase {
    function initialize() { AppBase.initialize(); }
    function getInitialView() { return [new TrailField()]; }
}
