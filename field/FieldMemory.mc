import Toybox.Graphics;
import Toybox.System;

// 只保留本次字段实例的最高读数和采样次数，不写文件或 FIT。
class FieldMemory {
    var high = 0;
    var samples = 0;
    var available = true;

    function readBytes() {
        return System.getSystemStats().usedMemory;
    }

    function sample() {
        if (!available) { return; }
        try {
            var used = readBytes();
            if (used==null || used<=0) {
                available = false;
                return;
            }
            if (used>high) { high = used; }
            samples++;
        } catch (e) {
            // 测量中断后不再用旧的最高值代表完整采样。
            available = false;
        }
    }

    function draw(dc) {
        var w = dc.getWidth();
        var h = dc.getHeight();
        if (w<230 || h<230) { return; }
        var font = Graphics.FONT_XTINY;
        var step = Graphics.getFontHeight(font);
        var top = h/2+17;
        var valid = available && samples>0;
        var line = valid ? "RAM "+high.toString()+" B" : "RAM --";
        var count = "N "+samples.toString();
        // 保留红点、失锁提示和原比例尺。字体放大无法容纳时不叠加。
        var width = dc.getTextWidthInPixels(line,font);
        var other = dc.getTextWidthInPixels(count,font);
        if (other>width) { width=other; }
        if (width>w*7/10 || top+3*step>=h*7/8) { return; }
        dc.setColor(Graphics.COLOR_BLACK,Graphics.COLOR_BLACK);
        dc.fillRectangle((w-width)/2-5,top-1,width+10,step*2+2);
        dc.setColor(valid && high<=205*1024 ? Graphics.COLOR_WHITE : Graphics.COLOR_YELLOW,
                    Graphics.COLOR_BLACK);
        dc.drawText(w/2,top,font,line,Graphics.TEXT_JUSTIFY_CENTER);
        dc.drawText(w/2,top+step,font,count,Graphics.TEXT_JUSTIFY_CENTER);
    }
}
