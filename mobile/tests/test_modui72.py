"""Parcours Windows hors écran sur un catalogue fictif."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch


class Service:
    preview=True

    def __init__(self):
        self.calls=[]
        self.repo=dict(id="demo",repo="exemple/Orbite",name="Orbite",repoType="mod",star=True,active=True,
                       summary=dict(tag="v2.0",stable="v2.0",update=True,status="Mise à jour disponible"),
                       releases=[],local="v1.0",downloaded="v2.0",approved=True)
        self.plan=dict(signature="plan-1",ready=True,bytes=2024,files=[
            dict(source="orbite.asi",destination="bin/plugins/orbite.asi",action="replace"),
            dict(source="reglages.ini",destination="bin/plugins/reglages.ini",action="keep")])
        self.record=dict(state="update",confidence="high",method="plugins",tag="v2.0",source="INSTALL.md",comparison="comparison-1",
                         guide="<img src='local'>",explanation="Le guide indique le dossier des extensions.",
                         destination="bin/plugins",plan=self.plan,version="v1.0",backups=1,previous="v0.9",
                         bytes=2024,backupBytes=1536,rules=[dict(source=".",destination="bin/plugins")])
        self.data=dict(last=0,prefs={},repos=[self.repo],jobs=[],counts={})

    def mod_action(self,op,rid,**options):
        self.calls.append((op,rid,options))
        if op=="template":return dict(content='{"alpha":false,"beta":true}',merged='{"alpha":true,"beta":true}')
        if op=="view" and not rid:return dict(root="Atelier",candidates=["Atelier","Autre"],keep=3,repos={"demo":self.record})
        return self.record


@unittest.skipUnless(sys.platform=="win32","Client Qt pour Windows")
class InstallationUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        cls.addClassCleanup(sys.path.pop,0)
        with patch.dict(os.environ,QT_QPA_PLATFORM="offscreen"):
            import desk71,modui72
            cls.app=desk71.application()
        cls.ui=desk71
        cls.mods=modui72

    def setUp(self):
        self.service=Service()
        self.win=w=self.ui.Unified(self.service)
        self.addCleanup(w.shutdown)
        self.addCleanup(self.dismiss)
        w.sync_timer.stop()
        w.timer.stop()
        w.show()
        w.received(self.service.data)
        self.enterContext(patch.object(w,"refresh"))
        self.enterContext(patch.object(w,"submit",lambda key,work,done,**kw:done(work())))
        self.send=self.enterContext(patch.object(w,"send"))
        self.win.resize(1180,754)
        w.navigate(9)
        self.settle()

    def dismiss(self):
        for _ in range(10):
            dialog=self.app.activeModalWidget()
            if not dialog:break
            dialog.reject()
            self.settle()

    def settle(self):
        for _ in range(4):self.app.processEvents()

    def dialog(self):
        self.settle()
        result=self.app.activeModalWidget()
        self.assertIsNotNone(result)
        return result

    def click(self,label):
        from PySide6.QtWidgets import QPushButton
        target=self.app.activeModalWidget() or self.win
        button=next((b for b in target.findChildren(QPushButton) if b.isVisible() and b.text()==label),None)
        self.assertIsNotNone(button,label)
        self.assertTrue(button.isEnabled(),label)
        button.click()
        self.settle()

    def geometry(self,target):
        from PySide6.QtWidgets import QPushButton,QScrollArea,QTableWidget
        for kind in (QScrollArea,QTableWidget):
            for area in target.findChildren(kind):
                if area.isVisible():
                    self.assertEqual(area.horizontalScrollBar().maximum(),0)
        for b in target.findChildren(QPushButton):
            if b.isVisible():
                self.assertGreaterEqual(b.width()+3,b.minimumSizeHint().width(),b.text())
                self.assertGreaterEqual(b.height(),24,b.text())

    def labels(self,target):
        from PySide6.QtWidgets import QLabel
        self.settle()
        return [getattr(x,"full",x.text()) for x in target.findChildren(QLabel) if x.isVisible()]

    def smart_profile(self):
        self.service.repo.update(releases=[dict(id="r2",tag="v2.0",at=12,file="demo.zip",size=128)],
                                 verifiedTag="v1.0",installAfter=True)
        self.service.record.update(smartEligible=True,lastInstall73=dict(tag="v1.0",at=1700000000000))
        self.win.received(dict(self.service.data,prefs=dict(install72=dict(smartInstall=True),installAfter=True)))
        self.settle()

    def test_smart_global_toggle_waits_for_confirmed_settings(self):
        self.win.settings(2)
        self.settle()
        def toggle():
            return next(x for x in self.win.holder.findChildren(self.ui.Switch) if
                        x.isVisible() and x.accessibleName()=="Installation intelligente automatique des mods")
        self.assertFalse(toggle().isChecked())
        toggle().click()
        self.send.assert_called_once_with(dict(kind="install-pref",target="global",
                                             value=dict(field="smartInstall",before=None,next=True)))
        self.assertFalse(toggle().isChecked())
        self.smart_profile()
        self.assertTrue(toggle().isChecked())
        self.win.mods.local["rootVersion"]="2.5.0"
        self.win.mods.render_settings()
        self.assertIn("Version LMB détectée   ·   2.5.0",self.labels(self.win))
        for size in ((840,450),(1180,754),(1550,900)):
            self.win.resize(*size)
            self.settle()
            self.geometry(self.win)
        toggle().click()
        self.send.assert_called_with(dict(kind="install-pref",target="global",
                                         value=dict(field="smartInstall",before=True,next=False)))
        self.click("Réglages avancés")
        names={c.accessibleName() for c in self.dialog().findChildren(self.mods.ComboBox)}
        self.assertIn("Autoriser les préversions",names)
        for name in ("Installation automatique","Téléchargement automatique","Conserver mes configurations",
                     "Sauvegarde étendue avant installation","Attendre la fermeture du jeu"):
            self.assertNotIn(name,names)
        self.click("Enregistrer")
        self.assertEqual(self.send.call_count,2)

    def test_ceiling_waits_for_server_and_diagnosis_keeps_play_separate(self):
        from PySide6.QtWidgets import QPlainTextEdit
        self.win.settings(2)
        self.smart_profile()
        combo=next(b for b in self.win.holder.findChildren(self.mods.ComboBox)
                   if b.isVisible() and b.accessibleName()=="Mode maximal")
        self.assertEqual([combo.itemText(i) for i in range(combo.count())],["Automatique","Assisté","Manuel"])
        combo.setCurrentIndex(combo.findData("assisted"))
        self.send.assert_called_once_with(dict(kind="install-pref",target="global",
                                             value=dict(field="modeLimit73",before=None,next="assisted")))
        self.assertEqual(combo.currentData(),"auto")
        self.service.record.update(mode73="assisted",smartEligible=False,asset73="verified",tag="v2.0",
                                   destination73="verified",replacement73="unknown",deps73="unknown",
                                   compat73="unknown",play73="loaded")
        self.click("Installations")
        self.click("Configurer")
        self.geometry(self.dialog())
        self.assertIn("Mode retenu   ·   Assisté",self.labels(self.dialog()))
        self.click("Détail des vérifications")
        self.geometry(self.dialog())
        body=self.dialog().findChild(QPlainTextEdit).toPlainText()
        self.assertIn("Chargement confirmé, essai à valider",body)
        self.assertIn("Non établie par le guide",body)
        self.assertNotIn("Conflit établi",body)

    def test_smart_plan_read_only_and_installation_proof(self):
        from PySide6.QtWidgets import QPushButton,QTableWidget
        self.smart_profile()
        self.click("Configurer")
        labels=self.labels(self.dialog())
        for label in ("Disponible","Activé","v1.0   ·   vérifiée","bin/plugins","Dernière installation réussie"):
            self.assertIn(label,labels)
        self.assertTrue(any(label.endswith("·   v1.0") for label in labels))
        self.geometry(self.dialog())
        self.click("Voir le plan d’installation")
        self.geometry(self.dialog())
        table=self.dialog().findChild(QTableWidget)
        self.assertEqual(table.item(0,1).text(),"bin/plugins/orbite.asi")
        self.assertEqual(table.item(1,2).text(),"Préserver")
        self.assertEqual([b.text() for b in self.dialog().findChildren(QPushButton) if b.isVisible()],["Fermer"])
        self.dismiss()
        self.win.detail(self.win.rows[0])
        title="Marquer comme installée après extraction"
        self.assertNotIn(title,self.labels(self.dialog()))
        self.dismiss()
        self.win.settings(0)
        self.assertNotIn(title,self.labels(self.win))
        self.send.assert_not_called()
        self.assertTrue(all(op=="view" for op,_,_ in self.service.calls))

    def test_smart_conflict_advice_is_never_an_authorization(self):
        from PySide6.QtWidgets import QPushButton
        self.smart_profile()
        self.service.record.update(advice=[dict(id=0,target="manual",reason="conflict")],
                                   smartEligible=False,state="conflict",reason="conflict")
        self.service.plan.update(ready=False,conflicts=["Ressource partagée"])
        self.click("Configurer")
        self.assertIn("Indisponible",self.labels(self.dialog()))
        self.assertIn(self.mods.ERRORS["conflict"],self.labels(self.dialog()))
        self.click("Voir le plan d’installation")
        self.assertIn("Groupe 1   →   Vérifier manuellement   ·   conflit signalé",self.labels(self.dialog()))
        for b in self.dialog().findChildren(QPushButton):
            self.assertNotIn(b.text(),("Installer","Mettre à jour","Autoriser la méthode"))
        for patch in (dict(id=True),dict(target="../"),dict(action="install"),dict(reason="<img>")):
            row=dict(self.service.record["advice"][0],**patch)
            self.assertEqual(self.mods.advice_text([row]),"")
        self.send.assert_not_called()

    def test_smart_asset_without_saved_policy_and_external_confirmation(self):
        self.smart_profile()
        r=self.service.repo
        asset=dict(file="demo.zip",asset=9,size=128)
        r.update(smartAsset=dict(asset,tag="v2.0"))
        r["releases"][0]["archives"]=[asset]
        self.win.mods.assets(r)
        self.assertEqual(self.dialog().findChild(self.mods.ComboBox).currentData(),"primary")
        self.dismiss()
        r.update(repoType="extension",browserExtension72=True)
        self.service.record.update(suggestedExternal="Atelier indépendant")
        self.win.mods.show("demo")
        self.assertIn("Atelier indépendant",self.labels(self.dialog()))
        self.click("Utiliser le dossier détecté")
        self.click("Annuler")
        self.assertTrue(all(op=="view" for op,_,_ in self.service.calls))
        self.click("Utiliser le dossier détecté")
        self.click("Associer")
        self.assertIn(("external-root","demo",dict(path="Atelier indépendant")),self.service.calls)
        self.send.assert_not_called()

    def test_sidebar_page_filters_and_resize(self):
        from PySide6.QtWidgets import QLineEdit
        self.assertEqual(self.app.platformName(),"offscreen")
        self.assertEqual(self.win.page_titles[self.win.page],"Installations")
        self.assertEqual(self.win.mods.list.rowCount(),1)
        for size in ((640,278),(840,450),(960,510),(1280,720),(1366,810)):
            with self.subTest(size=size):
                self.win.resize(*size)
                self.settle()
                self.assertEqual((self.win.width(),self.win.height()),size)
                self.geometry(self.win)
                for top,bottom in zip(self.win.nav,self.win.nav[1:]):
                    self.assertLess(top.geometry().bottom(),bottom.y())
        query=self.win.holder.findChild(QLineEdit)
        query.setText("absent")
        self.assertEqual(self.win.mods.list.rowCount(),0)
        query.clear()
        filters=self.win.mods.filter
        for name,count in (("manual",0),("update",1),("backups",1)):
            index=filters.findData(name)
            filters.setCurrentIndex(index)
            filters.activated.emit(index)
            self.assertEqual(self.win.mods.list.rowCount(),count)

    def test_root_confirmation_and_limits(self):
        self.win.settings(2)
        self.settle()
        self.geometry(self.win)
        self.click("Associer")
        self.dialog().reject()
        self.assertFalse(any(c[0]=="root" for c in self.service.calls))
        self.click("Associer")
        self.click("Associer")
        self.assertIn(("root","",{"path":"Autre"}),self.service.calls)
        number=next(c for c in self.win.holder.findChildren(self.mods.NumberField) if c.isVisible())
        self.assertGreaterEqual(number.minimum(),1)
        number.setValue(4)
        self.click("Appliquer")
        self.assertIn(("keep","",{"count":4}),self.service.calls)
        self.send.assert_not_called()

    def test_cleanup_preference_local_only_and_rollback(self):
        def toggle():
            self.win.settings(1)
            self.settle()
            return next(x for x in self.win.holder.findChildren(self.ui.Switch)
                        if x.isVisible() and x.accessibleName().startswith("Nettoyer"))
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

    def test_recycled_download_cannot_open_but_can_download_again(self):
        from PySide6.QtWidgets import QPushButton
        from types import SimpleNamespace
        release=dict(id="file",tag="v2.0",at=12,file="exemple.asi",size=2)
        job=dict(id="job",at=12,state="done",release="file",fileOnly=True)
        self.service.repo["releases"]=[release]
        self.service.data["jobs"]=[job]
        self.win.received(dict(self.service.data,last=10))
        self.win.detail(self.win.rows[0])
        def actions():
            return [b.text() for b in self.dialog().findChildren(QPushButton) if b.isEnabled() and b.isVisible()]
        self.assertIn("Dossier",actions())
        local=dict(job,recycled=True)
        with patch.object(self.service,"agent",SimpleNamespace(jobs={"job":local}),create=True):
            self.win.received(self.win.data)
            self.assertNotIn("Dossier",actions())
            self.assertIn("Télécharger à nouveau",actions())
            self.assertEqual(self.win.cfg["transfers"][0][1][7],"")
            self.win.destination("job")
            self.send.assert_not_called()
        self.dismiss()
        self.win.received(dict(self.win.data,jobs=[local]))
        self.win.mods.show("demo")
        self.assertNotIn("Ouvrir le dossier",actions())
        self.assertIn("Télécharger à nouveau",actions())
        self.win.mods.request("open","demo")
        self.assertFalse(any(op=="open" for op,_,_ in self.service.calls))
        self.win.destination("job")
        self.send.assert_not_called()
        self.win.request_files(release,True)
        self.send.assert_called_once_with(dict(kind="again",target="file",value=None))
        new=dict(job,id="new")
        self.win.received(dict(self.win.data,jobs=[local,new]))
        self.assertIs(self.win.job(release),new)

    def test_game_executable_is_local_optional_and_never_launched(self):
        from PySide6.QtWidgets import QPushButton
        path="C:/Atelier/Exemple.EXE"
        with patch.object(self.mods.QFileDialog,"getOpenFileName",return_value=(path,"")) as picker:
            self.win.settings(2)
            self.settle()
            choose=next(b for b in self.win.holder.findChildren(QPushButton)
                        if b.isVisible() and b.text()=="Choisir un fichier .exe")
            self.assertFalse(choose.isEnabled())
            choose.click()
            picker.assert_not_called()
            with patch.object(self.service,"preview",False),patch("os.startfile") as launch:
                self.win.settings(2)
                self.settle()
                self.click("Choisir un fichier .exe")
                self.dialog().reject()
                self.settle()
                self.assertFalse(any(c[0]=="game" for c in self.service.calls))
                picker.return_value=("C:/Atelier/Exemple.cmd","")
                self.click("Choisir un fichier .exe")
                self.assertIsNone(self.app.activeModalWidget())
                picker.return_value=(path,"")
                self.click("Choisir un fichier .exe")
                self.click("Enregistrer")
                self.assertIn(("game","",dict(path=path)),self.service.calls)
                self.win.mods.local["game"]=path
                self.win.mods.render_settings()
                self.settle()
                self.geometry(self.win)
                self.click("Retirer l’association")
                self.assertNotIn(("game","",dict(path="")),self.service.calls)
                self.click("Retirer")
                self.assertIn(("game","",dict(path="")),self.service.calls)
                launch.assert_not_called()
        self.send.assert_not_called()

    def test_shared_options_without_local_paths(self):
        self.click("Configurer")
        self.click("Modifier la méthode")
        self.geometry(self.dialog())
        options={c.accessibleName():c for c in self.dialog().findChildren(self.mods.ComboBox)}
        m=options["Méthode d’installation"]
        self.assertEqual(m.count(),10)
        auto=options["Installation automatique"]
        self.assertFalse(auto.model().item(1).isEnabled())
        m.setCurrentIndex(m.findData("plugins"))
        self.click("Enregistrer")
        self.send.assert_called_once_with(dict(kind="install-pref",target="demo",
                                              value=dict(field="method",before=None,next="plugins")))

    def test_script_plain_text_and_folder_only(self):
        from PySide6.QtWidgets import QPlainTextEdit,QPushButton
        script=dict(path="scripts/aide.cmd",content="<b>Exemple</b>",changed=True)
        self.service.record.update(state="manual",scripts=[script])
        self.click("Configurer")
        self.click("Consulter")
        editor=self.dialog().findChild(QPlainTextEdit)
        self.assertTrue(editor.isReadOnly())
        self.assertEqual(editor.toPlainText(),script["content"])
        self.click("Ouvrir son dossier")
        self.assertEqual([x[0] for x in self.service.calls],["view","view"])
        self.click("Ouvrir le dossier")
        self.assertEqual(self.service.calls[-1],("open","demo",dict(script=script["path"])))
        self.click("Fermer")
        self.click("Comparer les fichiers")
        self.assertFalse(any(b.text() in ("Installer","Mettre à jour") for b in self.dialog().findChildren(QPushButton)))
        self.send.assert_not_called()

    def test_rules_and_preview_only(self):
        from PySide6.QtWidgets import QLineEdit,QCheckBox,QPushButton
        for path in ("..","./assets","../test","C:/test","/test","bin/../scripts","\\\\partage\\x","file:stream"):
            with self.subTest(path=path),self.assertRaises(ValueError):self.mods.rule("x",path,False)
        self.assertEqual(self.mods.rule("assets/","mods\\Atlas\\",False),dict(source="assets",destination="mods/Atlas"))
        self.click("Configurer")
        self.click("Éditer les règles")
        self.click("Ajouter une règle")
        self.click("Mémoriser")
        self.assertFalse(any(op=="rules" for op,_,_ in self.service.calls))
        self.dialog().findChildren(QLineEdit)[2].setText("test.ini")
        self.dialog().findChildren(QCheckBox)[1].setChecked(True)
        self.click("Prévisualiser")
        self.geometry(self.dialog())
        self.assertFalse(any(b.text() in ("Installer","Mettre à jour") for b in self.dialog().findChildren(QPushButton)))
        self.dialog().reject()
        self.settle()
        self.click("Mémoriser")
        rules=self.service.record["rules"]+[dict(source="test.ini",exclude=True)]
        self.assertIn(("rules","demo",dict(rules=rules)),self.service.calls)
        self.send.assert_not_called()

    def test_install_restore_and_explicit_reapproval(self):
        self.service.plan.update(changes=["destinations"],ready=False)
        self.click("Configurer")
        self.click("Accepter la suggestion")
        self.click("Autoriser la méthode")
        self.assertFalse(any(c[0]=="approve" for c in self.service.calls))
        self.service.record.update(approvedMethod="plugins",approved=True)
        self.click("Autoriser")
        self.assertIn(("approve","demo",dict(signature="plan-1")),self.service.calls)
        self.click("Comparer les fichiers")
        self.click("Mettre à jour")
        self.assertFalse(any(c[0]=="install" for c in self.service.calls))
        self.click("Installer")
        self.assertIn(("install","demo",dict(signature="plan-1",comparison="comparison-1")),self.service.calls)
        self.click("Restaurer la version précédente")
        self.assertFalse(any(c[0]=="restore" for c in self.service.calls))
        self.click("Restaurer")
        self.assertIn(("restore","demo",{}),self.service.calls)

    def test_configuration_comparison_local_read_only(self):
        from PySide6.QtWidgets import QPlainTextEdit
        self.service.record["configs"]=[dict(destination="mods/config.json",options=["beta"])]
        self.click("Configurer")
        self.click("Comparer les modèles de configuration")
        self.geometry(self.dialog())
        self.click("Comparer")
        views=self.dialog().findChildren(QPlainTextEdit)
        self.assertEqual(len(views),2)
        self.assertTrue(all(v.isReadOnly() for v in views))
        self.assertIn('"alpha":false',views[0].toPlainText())
        self.assertIn('"alpha":true',views[1].toPlainText())
        self.assertEqual(self.service.calls[-1],("template","demo",dict(destination="mods/config.json")))
        self.send.assert_not_called()

    def test_conflict_forbids_install_and_shows_changes(self):
        from PySide6.QtWidgets import QPushButton,QPlainTextEdit
        self.service.plan.update(ready=False,conflicts=["Fichier appartenant à un autre projet"],
                                 changes=["destinations"],
                                 previousMethod={"destinations":[["module.asi","mods/module.asi"]]},
                                 method={"destinations":[["module.asi","bin/plugins/module.asi"]]})
        self.click("Configurer")
        self.click("Comparer les fichiers")
        strings=" ".join(x.toPlainText() for x in self.dialog().findChildren(QPlainTextEdit))
        self.assertIn("mods/module.asi",strings)
        self.assertIn("bin/plugins/module.asi",strings)
        self.assertIn("autre projet",strings)
        self.assertFalse(any(b.text() in ("Installer","Mettre à jour","Autoriser la méthode")
                             for b in self.dialog().findChildren(QPushButton)))

    def test_real_demo_engine_round_trip(self):
        # Le service crée son propre atelier éphémère. Le transport ne sort pas de ce test.
        from modservice72 import Service as Engine
        demo=self.service
        demo.load=lambda:demo.data
        reports=[]
        demo.change=lambda **kwargs:reports.append(kwargs)
        engine=Engine(demo)
        self.addCleanup(engine.temp.cleanup)
        demo.mod_action=engine.call
        demo.repo["tag"]="v2.0"
        self.win.mods.reload()
        self.click("Configurer")
        self.click("Accepter la suggestion")
        self.click("Autoriser la méthode")
        self.click("Autoriser")
        self.click("Comparer et installer")
        self.click("Installer")
        self.assertFalse(any((Path(engine.data["root"])/"bin"/"plugins").iterdir()))
        self.click("Installer")
        self.assertEqual(engine.call("view","demo")["state"],"verified")
        saved=next((Path(engine.data["root"])/"bin"/"plugins").glob("*.asi"))
        original=saved.read_bytes()
        self.dismiss()
        sample=next((engine.home/"demo").rglob("*.asi"))
        sample.write_text("Version 3",encoding="utf-8")
        demo.repo.update(tag="v3.0",downloaded="v3.0")
        demo.repo["summary"].update(tag="v3.0")
        self.win.mods.show("demo","analyze")
        self.click("Comparer et installer")
        self.click("Mettre à jour")
        self.click("Installer")
        self.assertEqual(saved.read_bytes(),b"Version 3")
        self.assertEqual(engine.call("view","demo")["backups"],1)
        self.click("Restaurer la version précédente")
        self.click("Restaurer")
        self.assertEqual(engine.call("view","demo")["state"],"restored")
        self.assertEqual(saved.read_bytes(),original)
        self.assertTrue(reports)
        self.assertTrue(all(r["kind"]=="install-state" for r in reports))
        self.assertNotIn(str(saved.parent),str(reports))
        self.assertNotIn("signature",str(reports))
        self.assertNotIn("rules",str(reports))

    def test_batch_approval_excludes_ambiguous_changes(self):
        from PySide6.QtWidgets import QTableWidget
        self.service.record["state"]="ready"
        self.assertTrue(self.mods.simple(self.service.record))
        self.assertFalse(self.mods.simple(dict(self.service.record,state="changed")))
        for key,value in (("scripts",["aide.cmd"]),("confidence","low"),("method","multi"),("ignored",True)):
            self.assertFalse(self.mods.simple(dict(self.service.record,**{key:value})))
        for key in ("changes","conflicts","scripts"):
            self.assertFalse(self.mods.simple(dict(self.service.record,plan=dict(self.service.plan,**{key:["x"]}))))
        self.click("Recommandations")
        self.dialog().findChild(QTableWidget).selectRow(0)
        self.click("Valider la sélection")
        self.assertFalse(any(c[0]=="approve" for c in self.service.calls))
        self.click("Autoriser")
        self.assertIn(("approve","demo",dict(signature="plan-1")),self.service.calls)
