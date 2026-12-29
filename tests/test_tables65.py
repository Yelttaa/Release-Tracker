"""Régressions visuelles du client Qt sur données fictives."""
import os
import queue
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch


@unittest.skipUnless(sys.platform=="win32","Client graphique Windows")
class TableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        import desktop65
        cls.ui=desktop65
        cls.app=desktop65.application()

    def test_partial_trend_tooltip_and_isolated_monthly_point(self):
        from datetime import date
        from PySide6.QtCore import QPointF
        from PySide6.QtWidgets import QToolTip
        from unittest.mock import Mock
        import model65
        rows=[["x/a",False,True,{"days":{"2026-01-08":[1,0,2]}}],["x/b",False,True,{}]]
        for period in (7,30):
            trend=self.ui.Trend(model65.series(rows,period,date(2026,1,8)),"#64e4c1")
            trend.resize(600,186)
            image=trend.grab().toImage()
            scale=image.devicePixelRatio()
            self.assertTrue(any(image.pixelColor(round(x*scale),round(y*scale)).name()=="#64e4c1"
                                for x in range(572,585) for y in range(79,92)))
            event=Mock()
            event.position.return_value=QPointF(578,85)
            with patch.object(QToolTip,"showText") as tip:
                trend.mouseMoveEvent(event)
                self.assertIn("2 publications",tip.call_args.args[1])
                self.assertIn("1/2 dépôts mesurés",tip.call_args.args[1])
                event.position.return_value=QPointF(30,85)
                trend.mouseMoveEvent(event)
                self.assertIn("Aucun contrôle réussi",tip.call_args.args[1])
            trend.deleteLater()

    def test_selected_row_hover_and_star(self):
        import Receiver as rt
        from PySide6.QtCore import QEvent,QPointF,Qt
        from PySide6.QtGui import QHoverEvent
        from PySide6.QtWidgets import QPushButton,QLabel
        with patch.object(rt,"build_opener",side_effect=AssertionError), \
             patch.object(rt,"protect",side_effect=AssertionError):
            w=self.ui.Window(rt,threading.Event(),queue.Queue(),None,True)
            w.setAttribute(Qt.WA_DontShowOnScreen,True)
            try:
                w.resize(1330,850)
                w.navigate(1)
                w.show()
                self.app.processEvents()
                t=w.tree
                self.assertFalse(t.showGrid())
                i=next(i for i,row in enumerate(w.visible) if not row[3].get("local"))
                self.assertEqual(t.item(i,2).text(),"—")
                self.assertTrue(t.item(i,2).textAlignment() & Qt.AlignVCenter.value)
                t.selectRow(i)
                t.setFocus()
                pt=QPointF(200,t.rowViewportPosition(1)+20)
                self.app.sendEvent(t.viewport(),QHoverEvent(QEvent.HoverMove,pt,pt,QPointF(-1,-1)))
                pix=t.viewport().grab()
                img=pix.toImage()
                scale=pix.devicePixelRatio()
                def color(row,col,offset=4):
                    x=t.columnViewportPosition(col)+offset
                    y=t.rowViewportPosition(row)+t.rowHeight(row)//2
                    return img.pixelColor(round(x*scale),round(y*scale))
                base=color(0,0)
                hover=color(1,0)
                selected=color(i,0)
                self.assertGreater(hover.lightness(),base.lightness())
                self.assertGreater(selected.green(),base.green())
                self.assertGreater(selected.green()-selected.red(),base.green()-base.red())
                for col in range(t.columnCount()):
                    if t.isColumnHidden(col):continue
                    self.assertEqual(hover,color(1,col))
                    for dx in (3,4,5):
                        self.assertEqual(selected,color(i,col,dx))
                badge=t.cellWidget(i,6).findChild(QLabel)
                self.assertTrue(badge.alignment() & Qt.AlignVCenter)
                self.assertEqual(rt.compare_versions(None,"v1.0"),"Version inconnue")
                self.assertEqual(badge.text(),"Non détectée")
                self.assertEqual(badge.height(),24)
                original=w.visible[i]
                t.cellWidget(i,0).findChild(QPushButton).click()
                self.assertNotEqual(original[1],next(r[1] for r in w.visible if r[0]==original[0]))
            finally:
                w.shutdown()
                w.deleteLater()
                self.app.processEvents()

    def test_portrait_has_transparent_corners(self):
        from PySide6.QtWidgets import QLabel
        from PySide6.QtGui import QPixmap,QColor
        import art65
        image=QPixmap(90,60)
        image.fill(QColor("#42b7a3"))
        for size in (28,34,44):
            label=QLabel()
            label.setFixedSize(size,size)
            art65.set_avatar(label,image)
            result=label.pixmap().toImage()
            self.assertEqual(result.width(),result.height())
            self.assertEqual(result.pixelColor(0,0).alpha(),0)
            self.assertEqual(result.pixelColor(result.width()//2,result.height()//2).name(),"#42b7a3")

    def test_separate_taskbar_identity(self):
        # Exercise the native API in a throwaway process, never change the test runner.
        subprocess.run([sys.executable,"-I","-B","-c","""
import ctypes as c
import sys
sys.path.insert(0,sys.argv[1])
import Receiver as rt
for preview,suffix in [(True,"Preview"),(False,"Desktop")]:
    assert rt.taskbar_identity(preview)
    value=c.c_wchar_p()
    assert c.windll.shell32.GetCurrentProcessExplicitAppUserModelID(c.byref(value))==0
    assert value.value=="ReleaseTracker.Windows."+suffix
    c.windll.ole32.CoTaskMemFree(value)
""",os.path.dirname(os.path.abspath(self.ui.__file__))],check=True,timeout=15)
