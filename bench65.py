"""Mesure isolée du processus d’aperçu Windows (un cœur = 100 %)."""
import ctypes as c
import sys
import time
import threading
import queue
import Receiver as rt


def working_set():
    class Counters(c.Structure):
        _fields_ = [("size", c.c_uint), ("faults", c.c_uint)] + [
            ("field" + str(i), c.c_size_t) for i in range(8)]
    stats = Counters()
    if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1), c.byref(stats), c.sizeof(stats)):
        raise c.WinError()
    return stats.field1 / 1048576


def measure(label, pump, count=5):
    pump()
    time.sleep(.25)
    pump()
    rss = []
    cpu, start = time.process_time(), time.monotonic()
    while time.monotonic()-start < count:
        time.sleep(.1)
        pump()
        rss.append(working_set())
    elapsed = time.monotonic()-start
    print(label, round(elapsed,2), round(sum(rss)/len(rss),2), round(100*(time.process_time()-cpu)/elapsed,3),flush=True)


if __name__ == "__main__":
    stop, requests = threading.Event(), queue.Queue()
    thread = threading.Thread(target=rt.tray, args=(stop,requests,True),daemon=True)
    thread.start()
    try:
        measure("tray",lambda:None)
        if "qt" in sys.argv:
            from desktop65 import application, Window
            app = application()
            ui = Window(rt,stop,requests,None)
            ui.show()
            pump, hide = app.processEvents, ui.hide
        else:
            ui = rt.Dashboard(None,stop,requests,True)
            pump, hide = ui.win.update, ui.win.withdraw
        measure("visible",pump)
        hide()
        measure("hidden",pump)
    finally:
        stop.set()
        thread.join(2)
