"""Mesure isolée du processus d’aperçu Windows (un cœur = 100 %)."""
import ctypes as c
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
    stop=threading.Event()
    measure('receiver',lambda:None,4)
    from desktop65 import application, Window,Qt
    app=application()
    ui=Window(rt,stop,queue.Queue(),None,True)
    ui.setAttribute(Qt.WA_DontShowOnScreen,True)
    ui.resize(975,724)
    ui.show()
    app.processEvents()
    ui.grab()
    measure('qt',app.processEvents,4)
    ui.hide()
    measure('hidden',app.processEvents,4)
    ui.shutdown()
