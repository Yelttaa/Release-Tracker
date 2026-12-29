"""Régressions Qt sans connexion, préférence réelle ni modification des écrans."""
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import unittest
from unittest.mock import patch


@unittest.skipUnless(sys.platform == "win32", "Client Qt pour Windows")
class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        cls.addClassCleanup(sys.path.pop, 0)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            import desk71
            cls.app = desk71.application()
        cls.ui = desk71

    def setUp(self):
        win = self.win = self.ui.Unified(SimpleNamespace(preview=True))
        self.addCleanup(win.shutdown)
        win.sync_timer.stop()
        win.timer.stop()
        win.show()
        tag = "v1.0." + "7"*55
        name = "Projet-" + "abcdefgh"*11
        release = dict(id="test-r", tag=tag, at=1_700_000_000_000, file="exemple.asi", size=2)
        repo = dict(id="test", name=name, repo="exemple/"+name, active=True, star=True,
                    summary=dict(tag=tag, stable=tag, update=True, status="Mise à jour disponible"),
                    releases=[release], local="v1")
        win.received(dict(last=0, prefs={}, repos=[repo], jobs=[], counts={}))
        self.settle()

    def settle(self):
        # Plusieurs passes sont nécessaires à Qt pour mettre à jour le viewport
        # après apparition d'une barre de défilement ou remplacement du menu.
        for _ in range(4):
            self.app.processEvents()

    def test_resize_all_pages(self):
        from PySide6.QtWidgets import QPushButton, QScrollArea, QTableWidget, QAbstractScrollArea
        win = self.win
        for page in range(9):
            win.navigate(page)
            for width, height in ((1280,638), (640,278), (1024,494), (1270,810)):
                with self.subTest(page=page, width=width):
                    win.resize(width,height)
                    self.settle()
                    self.assertEqual((win.width(),win.height()),(width,height))
                    self.assertTrue(all(b.isVisible() for b in win.nav))
                    for top, bottom in zip(win.nav,win.nav[1:]):
                        self.assertLess(top.geometry().bottom(),bottom.y())
                    for b in win.findChildren(QPushButton):
                        if b.isVisible():
                            self.assertGreaterEqual(b.height(),24,b.text())
                            self.assertGreaterEqual(b.width()+3,b.minimumSizeHint().width(),b.text())
                    for a in win.findChildren(QAbstractScrollArea):
                        if a.isVisible() and isinstance(a,(QScrollArea,QTableWidget)):
                            self.assertEqual(a.horizontalScrollBar().maximum(),0)
                            if isinstance(a,QTableWidget):
                                self.assertGreaterEqual(a.viewport().height(),54)
        self.assertTrue(win.side_mode[0])

    def test_collapsed_sidebar_can_expand_again_after_resize(self):
        from PySide6.QtWidgets import QPushButton
        win = self.win
        win.expanded = False
        for small, large in [((800,750),(1200,750)), ((1200,480),(1200,600))]:
            win.resize(*small)
            win.build_side()
            self.settle()
            for dimensions, expected in [(small,0), (large,1), (small,0)]:
                win.resize(*dimensions)
                self.settle()
                controls = [b for b in win.sidebar.findChildren(QPushButton)
                            if b.isVisible() and b not in win.nav and b.parentWidget() is win.sidebar]
                self.assertEqual(len(controls),expected,dimensions)
                self.assertFalse(win.expanded)

    def test_choose_version_and_archive(self):
        from art65 import choose_item, ComboBox
        from PySide6.QtCore import QTimer, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QPushButton
        for editable in (True,False):
            with self.subTest(editable=editable):
                seen = []
                def select():
                    dialog = self.app.activeModalWidget()
                    field = dialog.findChild(ComboBox)
                    if field is None:
                        dialog.reject()
                        return
                    seen.append(field.property("rtChevron"))
                    if editable:
                        field.lineEdit().selectAll()
                        QTest.keyClicks(field.lineEdit(),"v3.7")
                        QTest.keyClick(field.lineEdit(),Qt.Key_Return)
                    else:
                        field.setCurrentIndex(1)
                        next(b for b in dialog.findChildren(QPushButton) if b.isDefault()).click()
                QTimer.singleShot(20,select)
                timeout = QTimer()
                timeout.setSingleShot(True)
                timeout.timeout.connect(lambda: self.app.activeModalWidget() and self.app.activeModalWidget().reject())
                timeout.start(1500)
                try:
                    result = choose_item(self.win,"Choix","Sélection",["a.zip","b.zip"],0,editable)
                finally:
                    timeout.stop()
                self.assertEqual(seen,[True])
                self.assertEqual(result,("v3.7" if editable else "b.zip",True))

    def test_dialog_and_long_identifiers(self):
        from PySide6.QtWidgets import QScrollArea
        from inspect_ui71 import review_all
        win = self.win
        win.navigate(1)
        for launch in (lambda: win.detail(win.rows[0]), lambda: review_all(win),
                       win.download_preferences, lambda: win.download_preferences(win.rows[0][3]["source"])):
            launch()
            self.settle()
            dialog = self.app.activeModalWidget()
            self.assertIsNotNone(dialog)
            self.settle()
            screen = win.screen().availableGeometry()
            self.assertLessEqual(dialog.height(),screen.height()-35)
            self.assertLessEqual(dialog.width(),screen.width())
            for area in dialog.findChildren(QScrollArea):
                self.assertEqual(area.horizontalScrollBar().maximum(),0)
            dialog.reject()
            self.settle()
            self.assertIsNone(self.app.activeModalWidget())

    def test_arrow_render_and_filters(self):
        from PySide6.QtWidgets import QStyleOptionComboBox, QStyle
        win = self.win
        win.resize(640,278)
        win.navigate(4)
        self.settle()
        for field in (win.by_source,win.by_type,win.by_age):
            option = QStyleOptionComboBox()
            field.initStyleOption(option)
            bounds = field.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, field)
            self.assertGreaterEqual(bounds.width(),field.fontMetrics().horizontalAdvance(field.currentText()))
            # Un chevron clair et centré dans la partie droite du menu sombre.
            image = field.grab().toImage()
            dpr = image.devicePixelRatio()
            pixels = [(x,y) for x in range(image.width()-round(23*dpr),image.width()-round(8*dpr))
                      for y in range(round(5*dpr),image.height()-round(5*dpr))
                      if image.pixelColor(x,y).lightness() > 150]
            self.assertTrue(pixels)
            middle = sum(y for _,y in pixels)/len(pixels)
            self.assertLess(abs(middle-image.height()/2),2*dpr)

    def test_numeric_controls_step_without_caret_and_keep_manual_input(self):
        from art65 import NumberField
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QStyleOptionSpinBox, QStyle
        win = self.win
        win.resize(1100,950)
        win.navigate(8)
        win.settings(1)
        self.settle()
        fields = [f for f in win.findChildren(NumberField) if f.isVisible()]
        self.assertEqual([(f.minimum(),f.maximum()) for f in fields],[(1,4),(0,500)])
        with patch.object(win,"save"):
            for field in fields:
                field.setValue(2)
                option = QStyleOptionSpinBox()
                field.initStyleOption(option)
                for control, expected in [(QStyle.SC_SpinBoxUp,3),(QStyle.SC_SpinBoxDown,2)]:
                    rect = field.style().subControlRect(QStyle.CC_SpinBox,option,control,field)
                    self.assertTrue(field.rect().contains(rect))
                    self.assertGreaterEqual(rect.width(),24)
                    self.assertFalse(rect.intersects(field.lineEdit().geometry()))
                    QTest.mouseClick(field,Qt.LeftButton,Qt.NoModifier,rect.center())
                    self.assertEqual(field.value(),expected)
                    self.assertFalse(field.hasFocus() or field.lineEdit().hasFocus())
                    self.assertFalse(field.lineEdit().hasSelectedText())
                QTest.mouseClick(field.lineEdit(),Qt.LeftButton)
                self.assertTrue(field.hasFocus() or field.lineEdit().hasFocus())
                field.selectAll()
                QTest.keyClicks(field,str(field.maximum()))
                QTest.keyClick(field,Qt.Key_Up)
                self.assertEqual(field.value(),field.maximum())
                QTest.keyClick(field,Qt.Key_Down)
                self.assertEqual(field.value(),field.maximum()-1)
                self.assertFalse(field.lineEdit().hasSelectedText())
                field.setValue(field.minimum())
                field.stepDown()
                self.assertEqual(field.value(),field.minimum())

    def test_cancel_forms_and_reopen(self):
        from PySide6.QtCore import QTimer, Qt
        from PySide6.QtTest import QTest
        from inspect_ui71 import options
        win = self.win
        row = win.rows[0]
        self.assertEqual(self.app.platformName(),"offscreen")
        dismissed = []
        def cancel():
            dialog = self.app.activeModalWidget()
            if dialog:
                dismissed.append(dialog.windowTitle())
                QTest.keyClick(dialog,Qt.Key_Escape)
                if dialog.isVisible():
                    dismissed.clear()
                    dialog.reject()
        with patch.object(win,"send") as send:
            for launch in (win.add, lambda: win.customize(row), lambda: options(win,row),
                           lambda: options(win,row,True)):
                QTimer.singleShot(30,cancel)
                launch()
            send.assert_not_called()
        self.assertEqual(len(dismissed),4)
        win.setAttribute(Qt.WA_DontShowOnScreen,True)
        with patch.object(win.client,"preview",False), patch.object(win,"save") as save:
            win.close()
            self.assertFalse(win.isVisible() or win.stop.is_set())
            save.assert_called_once()
            win.reveal()
            self.assertTrue(win.isVisible())

    def test_keyboard_combo_and_publication(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QScrollArea, QPlainTextEdit
        win = self.win
        win.navigate(1)
        self.settle()
        field = win.holder.findChild(self.ui.QComboBox)
        field.showPopup()
        self.settle()
        view = field.view()
        self.assertTrue(view.isVisible())
        items = [view.visualRect(field.model().index(i,0)) for i in range(field.count())]
        self.assertTrue(all(rect.height() >= 28 for rect in items))
        self.assertTrue(all(a.bottom() < b.top() for a,b in zip(items,items[1:])))
        self.assertLess(abs(view.viewport().height() - sum(rect.height() for rect in items)),8)
        QTest.keyClick(field.view(),Qt.Key_Escape)
        self.assertFalse(field.view().isVisible())
        publication = dict(win.rows[0][3]["source"]["releases"][0],read=True,
                           notes=("Texte français. " * 1200) + "f"*180)
        win.notes(publication)
        self.settle()
        dialog = self.app.activeModalWidget()
        self.assertIsNotNone(dialog)
        notes = dialog.findChild(QPlainTextEdit)
        self.assertEqual(notes.toPlainText(),publication["notes"])
        self.assertTrue(notes.isReadOnly())
        for area in [notes, *dialog.findChildren(QScrollArea)]:
            self.assertEqual(area.horizontalScrollBar().maximum(),0)
        QTest.keyClick(dialog,Qt.Key_Escape)
        self.assertFalse(dialog.isVisible())
