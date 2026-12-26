"""Rendu depuis les widgets Qt fictifs, sans accès au bureau ni au profil."""
import sys
import queue
import threading
from pathlib import Path
from unittest.mock import patch
import Receiver as rt
from desktop65 import Window,application,Qt

app=application()
out=Path("preview65")
out.mkdir(exist_ok=True)
with patch.object(rt,"build_opener",side_effect=AssertionError), patch.object(rt,"protect",side_effect=AssertionError):
    ui=Window(rt,threading.Event(),queue.Queue(),None,True)
    ui.setAttribute(Qt.WA_DontShowOnScreen,True)
    ui.resize(1320,864)
    for i in [int(v) for v in sys.argv[1:]] or range(9):
        ui.hide()
        ui.navigate(i)
        ui.show()
        for _ in range(4):app.processEvents()
        assert ui.grab().save(str(out/f"{i}.png"))
    ui.shutdown()
