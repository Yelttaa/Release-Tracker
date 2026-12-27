import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows
import summary7


class SummaryTests(unittest.TestCase):
    def summarize(self, body):
        with patch.object(summary7.notes65, "translate", side_effect=OSError):
            result = summary7.summarize(dict(id="gh-123", tag="v2.3.0", original=body))
        return "\n".join(line for section in result["notes"] for line in section)

    def test_short_release_and_previous(self):
        text = self.summarize("**2.3**\n- Fixed a crash when opening the settings menu.\n"
                              "## 2.2.0\n- Added old feature.\n## 2.30\n- Added unrelated feature.")
        self.assertIn("plantage à l’ouverture", text)
        self.assertNotIn("feature", text)

    def test_preserve_code_numbers_negation_and_french(self):
        text = self.summarize("## Notes\n- Do not overwrite `options.ini`.\n- Reduced loading time by 25%.\n"
                              "- Sauvegardez vos fichiers.\n- Added support for Windows 11.")
        for term in ("N’écrasez pas options.ini", "25%", "Sauvegardez vos fichiers", "Windows 11"):
            self.assertIn(term, text)

    def test_no_invention(self):
        self.assertEqual(self.summarize(""), "")
        self.assertEqual(self.summarize("## v2.3-beta1\n- Fixed a memory leak."), "")
        text = self.summarize("Added new mode after reboot.")
        self.assertIn("Added new mode after reboot.", text)
