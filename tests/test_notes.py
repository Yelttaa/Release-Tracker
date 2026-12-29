"""Synthetic fixtures only. No network, Windows profile or dispatch."""
import json
import os
import time
import unittest
from unittest.mock import patch
import notes65 as notes
import Receiver as rt
from tools import tracker
from test_tracker import release


class Notes(unittest.TestCase):
    def test_select_tag_even_if_not_first(self):
        row=dict(tag_name="v2.1.0",body="""## [Unreleased]
- Experimental cards
## [2.1.0] - 2026-03-01
### Fixed
* Fixed a crash loading `dark.json` in **API** v3.1.
* Fixed a crash loading `dark.json` in **API** v3.1.
### Credits
- Someone else
## v2.0.0
- Added obsolete features.
""")
        summary,_=notes.details(row,False)
        self.assertIn("Corrections de bugs",summary)
        self.assertEqual(summary.count("dark.json"),1)
        for word in ("obsolete","Experimental","Someone","`","**"):self.assertNotIn(word,summary)

    def test_noise_and_missing_notes(self):
        for body in ("","## Fixes","Thanks to everyone!\n[Donate](https://example.org)",
                     "## v1.1.1\n- Fixed the old issue."):
            out,_=notes.details(dict(tag_name="v2",body=body))
            self.assertIn("Aucune note",out)

    def test_translation_rejected_without_facts(self):
        raw="Do not install `app.exe` before upgrading to v1.7."
        for error,value in [(ValueError(),None),(None,["Installez app.exe avant de passer à v1.7."]),
                            (None,["Ne pas installer app.exe avant de passer à v1.9."]),(None,[])]:
            with patch.object(notes,"translate",side_effect=error,return_value=value):
                self.assertIn(raw.replace("`",""),notes.details(dict(body=raw))[0])

    def test_french_and_english(self):
        with patch.object(notes,"translate",return_value=["Ajout de deux profils."]) as tr:
            raw="## New\nAdded two profiles.\n## Fixed\nCorrection du menu des favoris."
            s,_=notes.details(dict(body=raw))
            tr.assert_called_once_with(["Added two profiles."])
            self.assertIn("Ajout de deux profils.",s)
            self.assertIn("Correction du menu des favoris.",s)
            self.assertNotIn("Incompatibilités",s)
            self.assertIn("Added two",notes.details(dict(body=raw),False)[0])

    def test_sections_and_caveats(self):
        raw="**New**\n- Added file support. This requires v4.1.\n**Fixed**\n- Settings are now saved.\n**Updating?**\n1. Close the program.\n2. Extract the archive.\n**Warning:** Back up `data.json` first."
        groups=notes.extract(dict(body=raw))
        self.assertEqual([x[0] for x in groups],[5,5,4,0,1])
        self.assertIn("requires v4.1",groups[3][1])

    def test_ten_important_changes_and_whole_sentences(self):
        raw="\n".join(f"- Ajout du mode {i} "+("é🎨"*85)+" fin." for i in range(25))
        raw+="\n## Breaking changes\n- Incompatible avec v1.2."
        row=dict(release(2,True),body=raw,name="")
        summary,_=notes.details(row,False)
        self.assertEqual(summary.count("• "),10)
        packet=self.packet(row,summary)
        self.assertLessEqual(len(notes.encode(packet)),3850)
        content=packet["message"]
        for line in content.splitlines():
            if line.startswith("•"):self.assertTrue(line.endswith("."))
        for token in ("Incompatible","example.zip","42 octets","Préversion","v1 → v2",row["html_url"]):
            self.assertIn(token,content)

    def packet(self,row,summary):
        link=tracker.archive_url(row)
        content=notes.message(row,"Préversion","v1 → v2","01/01/2026",summary,link)
        return tracker.payload(os.urandom(18).hex(),"Exemple",content,row["html_url"],link,4)

    def test_two_phone_commands_signed_repeatable(self):
        row=release(2,True)
        body=self.packet(row,"Notes")
        actions=body["actions"]
        self.assertEqual([a["label"] for a in actions],["🖥️ Ouvrir sur PC","📥 ZIP sur PC"])
        self.assertTrue(all(a["clear"] is False and "\n" not in a["label"] for a in actions))
        self.assertTrue(all(a["action"]=="http" for a in actions))
        self.assertNotIn("click",body)
        self.assertIn(row["html_url"],body["message"])
        _,key=rt.keys(body["topic"])
        for i,url in enumerate([row["html_url"],tracker.archive_url(row)]):
            for _ in range(2):self.assertEqual(rt.check(actions[i]["body"],key,time.time(),bool(i)),url)
            self.assertFalse(rt.check(actions[i]["body"]+"x",key,time.time(),bool(i)))
        self.assertEqual(body["priority"],4)

    def test_native_tap_in_test_and_release_notifications(self):
        row=release(1)
        for title in ("Exemple","[Simulation] [TEST V6.5] Exemple"):
            for archive in (None,tracker.archive_url(row)):
                body=tracker.payload(os.urandom(18).hex(),title,"Information",row["html_url"],archive)
                self.assertNotIn("click",body)
                self.assertTrue(body["message"].endswith(row["html_url"]))
                self.assertEqual(len(body["actions"]),2 if archive else 1)

    def test_no_download_for_unavailable_or_oversized_zip(self):
        import model65
        for size in (0,rt.cap+1):
            row=release(1)
            row["assets"][0]["size"]=size
            self.assertEqual(len(self.packet(row,"Notes")["actions"]),1)
            self.assertFalse(model65.release_archives(rt,"x/a","v1",row))
        self.assertEqual(len(model65.release_archives(rt,"x/a","v1",release(1))),1)
        self.assertFalse(model65.release_archives(rt,"x/a","v3",release(1)))
        self.assertFalse(tracker.compatible_zip("https://github.com/x/a/releases/download/v1/../a.zip"))

    def test_no_profile_or_topic_in_model_input(self):
        with patch.object(notes.Path,"is_file",return_value=True),patch.object(notes.subprocess,"run") as run:
            run.return_value.stdout=b'["ok"]'
            with patch.dict(os.environ,{"NTFY_TOPIC":os.urandom(12).hex()}):
                notes.translate(["Example only"])
            self.assertNotIn("NTFY_TOPIC",run.call_args.kwargs["env"])
            self.assertEqual(json.loads(run.call_args.kwargs["input"]),["Example only"])

    def test_partial_translation_retains_untranslated_warning(self):
        raw="Close the application. Do not remove config.json."
        with patch.object(notes,"translate",return_value=["Fermez l’application.","Supprimez config.json."]):
            s,_=notes.details(dict(body=raw))
        self.assertIn("Fermez l’application. Do not remove config.json.",s)

    def test_translate_mixed_bullet_preserves_names_and_files(self):
        body="Fermez le programme. Open `Sample Tool.exe` with `config.json` before updating to v4.2."
        def fake(batch):
            self.assertEqual(batch,["Open ZXQ1 with ZXQ2 before updating to ZXQ3."])
            return ["Ouvrez ZXQ1 avec ZXQ2 avant de passer à ZXQ3."]
        with patch.object(notes,"translate",side_effect=fake):
            summary=notes.details(dict(body=body))[0]
        self.assertIn("Fermez le programme. Ouvrez Sample Tool.exe avec config.json avant de passer à v4.2.",summary)

    def test_invalid_or_reversed_markers(self):
        body="Copy `profile.ini` to `data.ini` before updating."
        for out in ["Copiez ZXQ1 avant la mise à jour.",
                    "Copiez ZXQ1 vers ZXQ1 avant la mise à jour.",
                    "Copiez ZXQ2 vers ZXQ1 avant la mise à jour.",
                    "Copiez ZXQ1 vers ZXQ3 avant la mise à jour.",
                    "Copiez ZXQ1 vers ZXQ2 après la mise à jour."]:
            with self.subTest(out=out),patch.object(notes,"translate",return_value=[out]):
                summary=notes.details(dict(body=body))[0]
                self.assertIn(body.replace("`",""),summary)
                self.assertNotIn("ZXQ",summary)

    def test_technical_names_and_fallback(self):
        src="The installer knows Sample Studio and the Beta edition of Demo Tool."
        prepared,terms=notes.prepare_sentence(src,[])
        self.assertEqual(list(terms.values()),["Sample Studio","Beta","Demo Tool"])
        self.assertIn("recognizes",prepared)
        with patch.object(notes,"translate",side_effect=lambda batch:batch):
            self.assertIn(src,notes.details(dict(body=src))[0])
        with patch.object(notes,"translate",return_value=["L’installateur reconnaît ZXQ1 et l’édition ZXQ2 de ZXQ3."]):
            self.assertIn("Sample Studio et l’édition Beta de Demo Tool.",notes.details(dict(body=src))[0])

    def test_consequence_must_survive_translation(self):
        src="Your items stay in storage, and putting one on fills your energy."
        first="Vos objets restent dans le stockage."
        second="Si vous en portez un, votre énergie est entièrement restaurée."
        for outputs,expected in (([first,second],first+" "+second),([first,""],src),([first],src)):
            with patch.object(notes,"translate",return_value=outputs):
                self.assertIn(expected,notes.details(dict(body=src))[0])

    def test_negative_warnings_and_order(self):
        for src,out in [("Never remove the backup.","Ne supprimez pas la sauvegarde."),
                        ("Restore after restarting.","Restaurez avant de redémarrer."),
                        ("You can't restore the files.","Vous pouvez restaurer les fichiers.")]:
            self.assertFalse(notes.trustworthy(src,out,[]))

    def test_translation_preference(self):
        state={}
        tracker.notification_edit(state,"x/a","prefs2:0,1,3,4,0",0)
        rule=state["notifications"]["x/a"]
        self.assertFalse(rule["translate"])
        self.assertEqual(rule["priority"],4)
