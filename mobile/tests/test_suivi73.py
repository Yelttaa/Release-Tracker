"""Parcours Qt des versions et des téléchargements, sans accès à un profil réel."""
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import unittest
from unittest.mock import patch


@unittest.skipUnless(sys.platform=="win32","Client Qt pour Windows")
class Suivi73(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        cls.addClassCleanup(sys.path.pop,0)
        with patch.dict(os.environ,QT_QPA_PLATFORM="offscreen"):
            import desk71
            cls.app=desk71.application()
        cls.ui=desk71

    def setUp(self):
        self.service=SimpleNamespace(preview=True)
        win=self.win=self.ui.Unified(self.service)
        self.addCleanup(win.shutdown)
        win.sync_timer.stop()
        win.timer.stop()
        win.show()
        win.resize(1240,810)
        files=[dict(id="r"+str(i),tag="v"+str(i),at=i*1000,file="exemple.asi",size=2)
               for i in [3,2,1]]
        self.repo=dict(id="demo",name="Atlas",repo="exemple/Atlas",repoType="mod",active=True,star=True,
            local="v1",downloaded="v2",localOrigin="download",summary=dict(status="Mise à jour",tag="v3",
            stable="v3",update=True),releases=files)
        self.data=dict(last=0,repos=[self.repo],jobs=[],prefs={},counts={})
        win.received(self.data)
        win.navigate(1)
        self.settle()
        spy=patch.object(win,"send")
        self.addCleanup(spy.stop)
        self.send=spy.start()

    def settle(self):
        for _ in range(4):self.app.processEvents()

    def dialog(self):
        self.settle()
        d=self.app.activeModalWidget()
        self.assertIsNotNone(d)
        return d

    def buttons(self):
        from PySide6.QtWidgets import QPushButton
        return [b for b in self.dialog().findChildren(QPushButton) if b.isEnabled() and b.isVisible()]

    def click(self,title,index=0):
        [b for b in self.buttons() if b.text()==title][index].click()
        self.settle()

    def fields(self):
        from PySide6.QtWidgets import QComboBox
        return {f.accessibleName():f for f in self.dialog().findChildren(QComboBox)}

    def test_three_versions_and_previous_release(self):
        from PySide6.QtWidgets import QLabel
        self.win.detail(self.win.rows[0])
        labels=self.dialog().findChildren(QLabel)
        self.assertEqual({l.accessibleName():l.toolTip() for l in labels if l.accessibleName()},
                         {"Installée":"v1","Téléchargée":"v2","Disponible":"v3"})
        self.assertTrue(any("déclarée après téléchargement" in l.text() for l in labels))
        self.click("Marquer comme installée",1)
        self.send.assert_called_once_with(self.ui.patch(self.repo,"local","v2"))

    def test_custom_edition_and_rejection(self):
        self.win.detail(self.win.rows[0])
        self.click("Modifier la version")
        field=self.fields()["Version installée"]
        self.assertEqual(set(field.itemText(i) for i in range(field.count())),{"","v1","v2","v3"})
        for value in ("v9/variante","8"*91):
            field.setEditText(value)
            self.click("Enregistrer")
            self.send.assert_not_called()
        field.setEditText("édition 4.1 + Fr")
        self.click("Enregistrer")
        self.send.assert_called_once_with(self.ui.patch(self.repo,"local","édition 4.1 + Fr"))

    def test_bulk_versions_clear(self):
        from inspect_ui71 import review_all
        review_all(self.win)
        self.click("Confirmer les versions")
        self.send.assert_not_called()
        review_all(self.win)
        field=next(iter(self.fields().values()))
        field.clearEditText()
        self.click("Confirmer les versions")
        self.send.assert_called_once_with(self.ui.patch(self.repo,"local",None))

    def test_download_preferences(self):
        self.win.download_preferences(self.repo)
        fields=self.fields()
        values={"Télécharger les nouveautés":("autoDownload",True),
                "Télécharger aussi les préversions":("allowBeta",True),
                "Ouvrir le dossier après téléchargement":("openFolder",False),
                "Supprimer l’archive après extraction":("deleteZip",False),
                "Garder les anciennes versions sur place":("keepOld",True),
                "Nettoyage des dossiers temporaires":("cleanupHours",48)}
        for label,(_,value) in values.items():
            f=fields[label]
            self.assertIsNone(f.currentData())
            f.setCurrentIndex(f.findData(value))
        self.click("Enregistrer")
        self.send.assert_called_once_with(*(self.ui.action("download-pref","demo",
            dict(field=k,before=None,next=v)) for k,v in values.values()))

    def test_cleanup_quarter_hour_global_and_override(self):
        label="Nettoyage des dossiers temporaires"
        for repo,source,target,previous in [(None,self.data["prefs"],"global",48),
                                            (self.repo,self.repo,"demo",39)]:
            with self.subTest(target=target):
                source["downloads73"]={"cleanupHours":previous}
                self.win.download_preferences(repo)
                field=self.fields()[label]
                self.assertEqual(field.currentText(),f"Après {previous} h")
                field.setCurrentText("Après 15 min")
                self.assertEqual(field.currentData(),0.25)
                self.click("Enregistrer")
                self.send.assert_called_once_with(self.ui.action("download-pref",target,
                    dict(field="cleanupHours",before=previous,next=0.25)))
                self.send.reset_mock()
                source["downloads73"]["cleanupHours"]=0.25
                self.win.download_preferences(repo)
                field=self.fields()[label]
                self.assertEqual(field.currentText(),"Après 15 min")
                self.assertEqual([field.itemData(i) for i in range(field.count())],
                                 ([None] if repo else [])+[0,0.25,48])
                self.click("Enregistrer")
                self.send.assert_not_called()

    def test_watch_and_extension_are_protected(self):
        self.win.download_preferences(self.repo)
        fields=self.fields()
        repo_type=fields["Type de dépôt"]
        cleanup=fields["Nettoyage des dossiers temporaires"]
        self.assertTrue(cleanup.isEnabled())
        repo_type.setCurrentIndex(repo_type.findData("unknown"))
        self.assertTrue(cleanup.isEnabled())
        repo_type.setCurrentIndex(repo_type.findData("extension"))
        self.assertFalse(cleanup.isEnabled())
        repo_type.setCurrentIndex(repo_type.findData("watch"))
        self.assertFalse(fields["Télécharger les nouveautés"].isEnabled())
        self.assertFalse(fields["Ouvrir le dossier après téléchargement"].isEnabled())
        self.click("Enregistrer")
        self.send.assert_called_once_with(self.ui.patch(self.repo,"repoType","watch"))
        self.win.download_preferences(dict(self.repo,browserExtension72=True))
        self.assertFalse(self.fields()["Nettoyage des dossiers temporaires"].isEnabled())

    def test_global_legacy_and_opt_in_defaults(self):
        self.data["prefs"]["keepZip"]=True
        self.win.download_preferences()
        fields=self.fields()
        self.assertFalse(fields["Supprimer l’archive après extraction"].currentData())
        self.assertFalse(fields["Télécharger les nouveautés"].currentData())
        self.assertEqual(fields["Nettoyage des dossiers temporaires"].currentData(),0)
        self.click("Enregistrer")
        self.send.assert_not_called()

    def test_primary_file_and_required_component(self):
        self.repo["releases"][0]["archives"]=[dict(asset=i,file=f,size=1)
                                              for i,f in enumerate(("demo.asi","demo.ini"),1)]
        self.win.download_preferences(self.repo)
        self.click("Choisir les fichiers de la publication")
        self.click("Mémoriser le choix")
        self.send.assert_not_called()
        expected=[]
        for name,f in self.fields().items():
            role="primary" if name.endswith(".asi") else "required"
            f.setCurrentIndex(f.findData(role))
            expected.append(dict(file=name.split()[-1],role=role))
        self.click("Mémoriser le choix")
        self.send.assert_called_once_with(self.ui.action("asset-policy","demo",dict(tag="v3",items=expected)))

    def test_cleanup_preference_local_only_and_rollback(self):
        def toggle():
            self.win.settings(1)
            self.settle()
            return next(x for x in self.win.holder.findChildren(self.ui.Switch)
                        if x.isVisible() and x.accessibleName().startswith("Autoriser le nettoyage"))
        self.assertFalse(toggle().isEnabled())
        with patch.object(self.service,"preview",False),patch("controls71.controls"), \
                patch.object(self.service,"settings",{},create=True), \
                patch.object(self.service,"remember",create=True) as remember:
            field=toggle()
            self.assertTrue(field.isChecked())
            field.click()
            self.assertIs(self.service.settings["cleanup48"],False)
            remember.assert_called_once_with()
            field=toggle()
            self.assertFalse(field.isChecked())
            remember.side_effect=OSError()
            field.click()
            self.assertFalse(field.isChecked())
            self.assertFalse(self.service.settings["cleanup48"])
        self.send.assert_not_called()

    def test_legacy_opt_in_never_offers_to_discard_personal_files(self):
        with patch.object(self.service,"preview",False),patch("controls71.controls"), \
                patch.object(self.service,"settings",{"cleanupModified15":True},create=True), \
                patch.object(self.service,"remember",create=True) as remember:
            self.win.settings(1)
            self.settle()
            self.assertFalse(any("modifiés" in x.accessibleName() for x in self.win.holder.findChildren(self.ui.Switch)))
            remember.assert_not_called()
            self.send.assert_not_called()

    def history(self,**status):
        job=dict(id="file",at=12,state="done",release="r2",fileOnly=True,verified=True)
        job.update(status)
        self.win.received(dict(self.data,last=10,jobs=[job]))
        self.win.tab(1)
        self.settle()
        return job

    def test_cleanup_clock_and_controls_survive_refresh_and_resize(self):
        now=1_800_000_000_000
        job=self.history(cleanupManaged=True,cleanupAt=now+872000,cleanupStatus="scheduled")
        from PySide6.QtWidgets import QPushButton
        label,actions,clean=self.win.cleanup_rows["file"]
        pin=next(b for b in actions.findChildren(QPushButton) if b.text()=="Toujours conserver")
        self.assertFalse(clean.isEnabled())
        self.assertEqual((clean.text(),pin.text()),("Nettoyer maintenant","Toujours conserver"))
        with patch.object(self.service,"preview",False),patch.object(self.win,"refresh"), \
                patch.object(self.service,"retention",create=True) as request, \
                patch.object(self.win,"submit",side_effect=lambda key,work,done:done(work())):
            for width in (1240,640,880,1240):
                self.win.resize(width,560)
                self.win.update_cleanup_rows(now)
                self.settle()
                self.assertEqual(label.text(),"Nettoyage dans 14 min 32 s")
                self.assertLessEqual(label.geometry().right(),label.parentWidget().width())
                self.assertFalse(label.geometry().intersects(actions.geometry()))
                self.assertEqual(self.win.job_area.horizontalScrollBar().maximum(),0)
                self.assertTrue(clean.isVisible() and pin.isVisible())
            self.win.update_cleanup_rows(now+1000)
            self.assertEqual(label.text(),"Nettoyage dans 14 min 31 s")
            clean.click()
            request.assert_called_once_with("clean","file")
            request.reset_mock()
            pin.click()
            request.assert_called_once_with("pin","file")
            self.send.assert_not_called()
            self.assertNotIn("recycled",job)

    def test_local_cleanup_state_wins_and_unverified_jobs_have_no_actions(self):
        job=self.history(cleanupAt=1,cleanupStatus="scheduled")
        label,actions,clean=self.win.cleanup_rows["file"]
        self.assertFalse(actions.isVisible())
        self.assertEqual(label.text(),"Nettoyage en attente du PC")
        local=dict(job,cleanupManaged=True,cleanupAt=0)
        with patch.object(self.service,"agent",SimpleNamespace(jobs={"file":local}),create=True):
            for state,caption in (("locked","fermeture du fichier"),("unavailable","indisponible"),
                                   ("personal","fichier ajouté"),("modified","fichier modifié"),
                                   ("pinned","toujours conserver"),("failed","Échec du nettoyage"),
                                   ("extension","extension de navigateur"),("manual","pour ce dossier"),
                                   ("recycled","Dossier mis à la Corbeille")):
                local["cleanupStatus"]=state
                self.win.draw_jobs()
                self.settle()
                self.assertIn(caption,label.text())
                self.assertEqual(clean.isVisible(),state in ("locked","failed","unavailable","manual"))
                self.assertEqual(actions.isVisible(),state not in ("pinned","recycled"))
            local["cleanupStatus"]="manual"
            self.win.data["retention72"]=[{"target":"file","value":"keep"}]
            self.win.draw_jobs()
            self.assertFalse(actions.isVisible())
            self.assertIn("en cours de vérification",label.text())

    def test_cleanup_intent_requires_trusted_source(self):
        for approved in (True,None,False):
            r=dict(self.repo,downloadOnly=True,approved=approved)
            self.win.download_preferences(r)
            self.assertEqual(self.fields()["Nettoyage des dossiers temporaires"].isEnabled(),approved is True)
            self.click("Annuler")

    def test_recycled_download_cannot_open_but_can_download_again(self):
        release=self.repo["releases"][1]
        job=dict(id="job",at=12,state="done",release=release["id"],fileOnly=True,verified=True)
        self.win.received(dict(self.data,last=10,jobs=[job]))
        self.win.detail(self.win.rows[0])
        self.assertIn("Dossier",[b.text() for b in self.buttons()])
        local=dict(job,recycled=True)
        with patch.object(self.service,"agent",SimpleNamespace(jobs={"job":local}),create=True):
            self.win.received(self.win.data)
            self.assertNotIn("Dossier",[b.text() for b in self.buttons()])
            self.assertIn("Télécharger à nouveau",[b.text() for b in self.buttons()])
            self.assertEqual(self.win.cfg["transfers"][0][1][7],"")
            self.win.destination("job")
            self.send.assert_not_called()
        self.dialog().reject()
        self.win.received(dict(self.win.data,jobs=[local]))
        self.win.destination("job")
        self.send.assert_not_called()
        self.win.request_files(release,True)
        self.send.assert_called_once_with(dict(kind="again",target="r2",value=None))
        new=dict(job,id="new")
        self.win.received(dict(self.win.data,jobs=[local,new]))
        self.assertIs(self.win.job(release),new)

    def test_external_update_waits_for_current_dialog(self):
        from PySide6.QtWidgets import QLabel
        self.win.detail(self.win.rows[0])
        self.click("Modifier la version")
        field=self.fields()["Version installée"]
        field.setEditText("v8-test")
        changed=dict(self.data,repos=[dict(self.repo,local="v4")])
        self.win.received(changed)
        self.assertEqual(field.currentText(),"v8-test")
        self.click("Annuler")
        self.win.received(changed)
        shown=next(l for l in self.dialog().findChildren(QLabel) if l.accessibleName()=="Installée")
        self.assertEqual(shown.toolTip(),"v4")
        self.send.assert_not_called()

    def test_blocked_downloads(self):
        p=self.repo["releases"][0]
        for rule in (dict(repoType="watch"),dict(ignore=p["tag"]),dict(approved=False),dict(active=False)):
            self.win.received(dict(self.data,repos=[dict(self.repo,**rule)]))
            self.assertFalse(self.win.download_options(self.win.rows[0]))
            self.assertFalse(self.win.eligible(p))
        self.win.received(self.data)
        self.assertTrue(self.win.eligible(p))
        self.assertFalse(self.win.eligible(dict(p,missing=True)))

    def test_retention_commands_stay_on_pc(self):
        calls=[]
        jobs=[dict(id="file",name="Atlas",deadline=1700000000000,pinned=False,recycled=None)]
        def immediate(kind,request,display):
            self.assertEqual(kind,"retention")
            display(request())
        def handler(op,job):
            calls.append((op,job))
            jobs[0]["pinned"]=op=="pin"
            return {"jobs":jobs}
        with patch.object(self.service,"preview",False), patch.object(self.win,"submit",immediate), \
                patch.object(self.service,"retention",handler,create=True):
            self.win.retention()
            self.click("Reporter de 24 h")
            self.click("Toujours conserver")
            self.click("Rétablir la règle")
            self.click("Fermer")
        self.assertEqual(calls,[("cleanup-list",None),("snooze","file"),("pin","file"),("unpin","file")])
        self.send.assert_not_called()
