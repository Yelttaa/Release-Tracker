"""Vues de traduction Qt. Données fictives, aucune connexion ni lecture du presse-papiers."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import time
import unittest
from unittest.mock import Mock, patch


@unittest.skipUnless(sys.platform == "win32", "Client Qt pour Windows")
class TranslationUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        cls.addClassCleanup(sys.path.pop, 0)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            import desk71, translation72
            cls.app = desk71.application()
        cls.desktop, cls.ui = desk71, translation72

    def setUp(self):
        self.client = SimpleNamespace(preview=True, call=Mock(), change=Mock(), api=Mock())
        self.win = w = self.desktop.Unified(self.client)
        self.addCleanup(w.shutdown)
        self.addCleanup(self.dismiss)
        w.sync_timer.stop()
        w.timer.stop()
        self.enterContext(patch.object(w, "refresh"))
        self.enterContext(patch.object(w, "submit", lambda key, work, done, **kw:done(work())))
        w.show()
        self.p = dict(id="r1", tag="v1", at=1700000000000, read=True, detail="rev", aiRevision=1,
                      aiState="queued", aiKind="full", aiPosition=3, notes="Aperçu court")
        self.repo = dict(id="a", name="Orbite", repo="exemple/Orbite", active=True, star=True,
                         summary=dict(tag="v1", stable="v1", status="À jour", update=False), releases=[self.p])
        self.snapshot = dict(last=0, prefs={}, repos=[self.repo], jobs=[], counts={})
        self.record = dict(id="r1", detail="rev", original="Original <img src='local'>", notes=[])
        self.client.call.return_value = self.record
        self.sync()

    def settle(self):
        for _ in range(5):
            self.app.processEvents()

    def dismiss(self):
        for _ in range(5):
            box = self.app.activeModalWidget()
            if not box:
                break
            box.reject()
            self.settle()

    def sync(self):
        self.win.received(deepcopy(self.snapshot))
        self.settle()

    def box(self):
        self.settle()
        result = self.app.activeModalWidget()
        self.assertIsNotNone(result)
        return result

    def notes(self):
        self.win.notes(self.p)
        return self.box().findChild(self.ui.Reader)

    def click(self, title):
        from PySide6.QtWidgets import QPushButton
        root = self.app.activeModalWidget() or self.win
        button = next(b for b in root.findChildren(QPushButton) if b.isVisible() and b.text() == title)
        self.assertTrue(button.isEnabled())
        button.click()
        self.settle()

    def geometry(self):
        from PySide6.QtWidgets import QScrollArea, QPushButton, QPlainTextEdit
        box = self.box()
        for width, height in ((640, 410), (830, 680), (544, 385)):
            box.resize(width, height)
            self.settle()
            for kind in (QScrollArea, QPlainTextEdit):
                for area in box.findChildren(kind):
                    if area.isVisible():
                        self.assertEqual(area.horizontalScrollBar().maximum(), 0, (kind, width))
            for b in box.findChildren(QPushButton):
                if b.isVisible():
                    self.assertGreaterEqual(b.width() + 3, b.minimumSizeHint().width(), b.text())

    def test_all_states_with_only_real_dates_and_positions(self):
        for state, expected in (("ready", "terminée"), ("queued", "en attente"), ("retry", "tentative"),
                                ("working", "en cours"), ("quota", "Quota atteint"), ("failed", "temporairement"),
                                ("partial", "partielle"), ("unavailable", "indisponible")):
            label, _ = self.ui.status(dict(aiState=state))
            self.assertIn(expected, label)
            self.assertNotIn("Position", label)
            self.assertNotIn(" à ", label)
        when = int(time.time() * 1000) + 3600000
        self.assertIn(self.ui._when(when), self.ui.status(dict(aiState="quota", aiAfter=when))[0])
        self.assertNotIn("Reprise", self.ui.status(dict(aiState="quota", aiAfter=10))[0])
        self.assertIn("résumé", self.ui.status(dict(aiKind="summary", aiState="working"))[0])

    def test_on_open_poll_is_conditional_and_new_revision_wins_over_stale_global_state(self):
        self.p.update(aiState="unavailable", aiRevision=0)
        self.record.update(aiState="queued", aiRevision=1, aiKind="summary",
                           original="## Setup\n- **Keep** `alpha.dll`\n" + "A" * 8000)
        reader = self.notes()
        self.assertIn("Setup\n• Keep alpha.dll", reader.body.toPlainText())
        self.assertTrue(reader.poll_timer.isActive())
        self.client.call.return_value = dict(id="r1", detail="rev", aiRevision=1, aiState="working",
                                            unchanged=True)
        reader.poll()
        self.client.call.assert_called_with("notes", dict(target="r1", afterRevision=1, afterDetail="rev"))
        self.assertIn("Génération", reader.state.text())
        self.assertIn("Keep alpha.dll", reader.body.toPlainText())
        self.client.call.return_value = dict(self.record, aiState="ready", aiRevision=2,
                                             notes=[["## Installation", "**Conservez** alpha.dll."]])
        reader.poll()
        self.sync()
        self.assertEqual(reader.body.toPlainText(), "Installation\n• Conservez alpha.dll.")
        self.assertIn("Résumé généré automatiquement.", reader.state.text())
        self.assertFalse(reader.poll_timer.isActive())
        self.assertFalse(reader.retry.isEnabled())
        self.assertEqual(self.client.call.call_count, 3)
        self.client.change.assert_not_called()
        self.click("Texte original")
        self.assertIn("Keep alpha.dll", reader.body.toPlainText())

    def test_poll_stops_for_quota_french_and_close(self):
        for state in ("quota", "original", "failed", "retry", "unavailable"):
            self.record.update(aiState=state, aiAfter=int(time.time()*1000)+60000)
            reader = self.notes()
            self.assertFalse(reader.poll_timer.isActive())
            self.dismiss()
        self.record.update(aiState="working", aiAfter=0)
        reader = self.notes()
        self.assertTrue(reader.poll_timer.isActive())
        reader.box.reject()
        self.assertFalse(reader.poll_timer.isActive())
        self.assertEqual(self.client.call.call_count, 6)

    def test_reader_updates_after_revision_preserves_explicit_original_and_handles_long_text(self):
        reader = self.notes()
        self.assertTrue(reader.body.isReadOnly())
        self.assertIn("Position 3", reader.state.text())
        self.assertFalse(reader.retry.isEnabled())
        self.assertFalse(reader.copy.isEnabled())
        self.assertEqual(reader.body.toPlainText(), self.record["original"])
        self.p.update(aiPosition=2)
        self.sync()
        self.client.call.assert_called_once_with("notes", dict(target="r1"))
        self.assertIn("Position 2", reader.state.text())
        full = [["Installation", "Conserver options.ini", "x" * 28000, "Fin de la publication."]]
        self.record.update(notes=full, fullNotes=full, summaryNotes=[["Résumé", "Conserver options.ini"]])
        self.p.update(aiRevision=2, aiState="ready")
        self.sync()
        self.assertIn("Fin de la publication.", reader.body.toPlainText())
        self.assertEqual(reader.kind.text(), "Traduction intégrale")
        self.assertTrue(reader.copy.isEnabled())
        self.geometry()
        self.click("Résumé français")
        self.assertEqual(reader.body.toPlainText(), "Résumé\n• Conserver options.ini")
        with patch.object(self.ui.QApplication, "clipboard") as cb:
            reader.copy.click()
            cb.return_value.setText.assert_called_once_with(reader.body.toPlainText())
        self.click("Texte original")
        self.p.update(aiRevision=3)
        self.sync()
        self.assertEqual(reader.body.toPlainText(), self.record["original"])
        self.assertFalse(reader.copy.isEnabled())
        self.client.change.assert_not_called()
        self.click("Fermer")
        self.assertFalse(self.win.translation_views)

    def test_failure_retry_is_shared_between_dialogs(self):
        self.p.update(aiState="failed")
        self.sync()
        reader = self.notes()
        reader.retry.click()
        reader.retry.click()
        self.dismiss()
        self.assertFalse(self.notes().retry.isEnabled())
        self.client.change.assert_called_once_with(kind="translationRequest", target="r1", value="retry")

    def test_request_switches_to_new_variant_without_extra_request(self):
        self.p.update(aiState="ready", aiKind="simple")
        self.record["notes"] = [["Améliorations", "Version simplifiée"]]
        self.sync()
        reader = self.notes()
        self.assertIn("simplifiée", reader.kind.text())
        self.click("Résumé français")
        self.client.change.assert_called_once_with(kind="translationRequest", target="r1", value="summary")
        self.p.update(aiRevision=2, aiState="working", aiKind="summary")
        self.sync()
        self.assertNotIn("simplifiée", reader.body.toPlainText())
        self.record["summaryNotes"] = [["Résumé", "Voici le résumé."]]
        self.p.update(aiRevision=3, aiState="ready")
        self.sync()
        self.assertIn("Voici le résumé.", reader.body.toPlainText())
        self.assertEqual(reader.kind.text(), "Résumé intelligent IA")

    def test_detail_identity_late_response_and_reconnect(self):
        self.client.call.return_value = dict(self.record, detail="ancien", original="Ne pas afficher")
        reader = self.notes()
        self.assertNotIn("Ne pas afficher", reader.body.toPlainText())
        self.client.call.side_effect = ConnectionError()
        reader.retry_at = 0
        self.sync()
        self.assertIn("indisponible", reader.hint.text())
        self.client.call.side_effect = None
        self.client.call.return_value = self.record
        reader.retry_at = 0
        self.sync()
        self.assertEqual(reader.body.toPlainText(), self.record["original"])
        self.p.update(withdrawn=True)
        self.sync()
        self.assertEqual(reader.body.toPlainText(), "Publication retirée.")
        self.assertFalse(reader.retry.isEnabled())
        self.dismiss()
        self.p.pop("withdrawn")
        self.sync()
        deferred = []
        with patch.object(self.win, "submit", lambda key, work, done:deferred.append(done)):
            self.notes()
            self.dismiss()
            deferred[0]((self.record, ""))
        self.assertFalse(self.win.translation_views)

    def test_isolated_cloud_preview_uses_the_desktop_transport(self):
        del self.client.call
        self.p.update(aiState="ready", aiKind="summary")
        self.record.update(aiKind="summary", notes=[["Performances", "Chargement accéléré."]])
        self.client.api.send.return_value = self.record
        self.sync()
        reader = self.notes()
        self.client.api.send.assert_called_once_with(op="desktop-notes", target="r1")
        self.assertIn("Chargement accéléré", reader.body.toPlainText())
        reader.controls["original"].click()
        self.assertIn("Original", reader.body.toPlainText())

    def test_production_shape_transport_and_original_read_on_demand(self):
        self.p.update(aiState="ready")
        self.snapshot["translationPrefs"] = dict(keepOriginal=False)
        self.record["notes"] = [["Mise à jour", "Nouvelle version"]]
        self.client.api.send.return_value = self.record
        self.sync()
        with patch.object(self.client, "preview", False):
            reader = self.notes()
            self.client.api.send.assert_called_once_with(op="desktop-notes", target="r1")
            self.assertNotIn("original", reader.texts)
            reader.controls["original"].click()
            self.assertIn("Original", reader.body.toPlainText())
            self.assertEqual(self.client.api.send.call_count, 2)
            reader.controls["full"].click()
            self.assertNotIn("original", reader.texts)
        self.client.call.assert_not_called()

    def test_preferences_limits_inheritance_and_ordering(self):
        self.win.settings(0)
        self.settle()
        self.click(self.ui.TITLE)
        editor = self.win.translation_views[self.box()].__self__
        self.assertEqual(editor.read(), self.ui.DEFAULTS)
        self.assertEqual(editor.read()["simpleAt"], 1500)
        self.assertEqual(editor.read()["summaryAt"], 3000)
        self.assertFalse(editor.save.isEnabled())
        self.geometry()
        editor.fields["summaryAt"].setValue(1200)
        self.assertFalse(editor.save.isEnabled())
        editor.fields["simpleAt"].setValue(1080)
        editor.fields["preferStars"].click()
        self.click("Enregistrer")
        expected = dict(self.ui.DEFAULTS, simpleAt=1080, summaryAt=1200, preferStars=False)
        self.client.change.assert_called_once_with(kind="translationSettings", target="global", value=expected)
        self.snapshot["translationPrefs"] = expected
        self.repo["translate"] = False
        self.sync()
        self.win.detail(self.win.rows[0])
        self.box()
        self.click(self.ui.TITLE)
        editor = self.win.translation_views[self.box()].__self__
        self.assertEqual(editor.read()["mode"], "original")
        self.assertTrue(editor.local.isChecked())
        editor.local.click()
        self.click("Enregistrer")
        self.client.change.assert_called_with(kind="translationSettings", target="a", value=None)

    def test_explicit_summary_threshold_preserved(self):
        self.snapshot["translationPrefs"] = dict(self.ui.DEFAULTS, summaryAt=5000)
        self.sync()
        self.win.settings(0)
        self.settle()
        self.click(self.ui.TITLE)
        editor = self.win.translation_views[self.box()].__self__
        self.assertEqual(editor.read()["summaryAt"], 5000)
        self.assertFalse(editor.save.isEnabled())
        self.client.change.assert_not_called()

    def test_preference_conflict_and_error_do_not_discard_edited_value(self):
        editor = self.ui.Preferences(self.win, self.repo)
        self.box()
        editor.local.click()
        editor.fields["mode"].setCurrentIndex(editor.fields["mode"].findData("summary"))
        self.repo["translationPrefs"] = dict(self.ui.DEFAULTS, detail="long")
        self.sync()
        self.assertFalse(editor.save.isEnabled())
        self.assertEqual(editor.read()["mode"], "summary")
        self.click("Relire les réglages synchronisés")
        self.assertEqual(editor.read()["detail"], "long")
        self.assertNotIn("backfill", editor.fields)
        self.assertNotIn("preferNew", editor.fields)
        editor.fields["keepOriginal"].click()
        self.client.change.side_effect = ConnectionError()
        self.click("Enregistrer")
        self.assertTrue(editor.save.isEnabled())
        self.assertFalse(editor.read()["backfill"])
        self.assertFalse(editor.read()["keepOriginal"])
        self.assertIn("indisponible", editor.message.text())

    def test_statistics_and_synchronization_without_fake_values(self):
        from PySide6.QtWidgets import QLabel
        self.ui.diagnostic(self.win)
        self.geometry()
        def contents():
            return " ".join(label.text() for label in self.box().findChildren(QLabel))
        self.assertIn("quota officiel", contents())
        self.assertNotIn("0 appels", contents())
        self.snapshot["translationStats"] = dict(remaining=0, limit=123, calls=123, neurons=38.45, averageMs=340)
        self.sync()
        self.assertIn("0 appels", contents())
        self.assertIn("38,45 neurones", contents())
        self.assertIn("340 ms", contents())
