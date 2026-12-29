"""Projection pour le conseiller. Aucun modèle distant ni dossier réel."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local72


class Projection(unittest.TestCase):
    def signals(self,**info):
        value=local72.abstract_plan(dict(files=["private/scripts/private.lua"],**info))
        self.assertEqual(value["groups"],[dict(id=0,structure="scripts",kind="lua")])
        self.assertEqual(set(value),{"groups","signals"})
        self.assertNotIn("private",repr(value))
        return value["signals"]

    def test_requirements_are_aggregated_and_missing_takes_priority(self):
        needs=dict(missing=["private"],verified=["private"],backup=True)
        self.assertEqual(self.signals(requirements73=needs),["dependency","prereqs_missing"])
        needs["missing"]=[]
        self.assertEqual(self.signals(requirements73=needs),["dependency","prereqs_verified"])
        for unknown in [None,{},dict(missing=[],verified=[]),dict(verified=["private"])]:
            self.assertEqual(self.signals(requirements73=unknown),[])

    def test_layout_needs_a_prior_structure(self):
        method=dict(structure=["private.lua"])
        plan=dict(method=method,changes=[])
        self.assertEqual(self.signals(plan=plan),[])
        plan["previousMethod"]=method.copy()
        self.assertEqual(self.signals(plan=plan),["layout_stable"])
        plan["previousMethod"]["structure"]=["old/private.lua"]
        self.assertEqual(self.signals(plan=plan),["layout_changed"])
        plan.update(conflicts=["private"],previousMethod=None,changes=["structure","private"])
        self.assertEqual(self.signals(plan=plan),["conflict","layout_changed"])
