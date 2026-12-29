"""Offline regression checks for the incremental research workflow."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from checks import CHECKS
from refresh import changes_between, check_inputs, plan_refresh
from run_research import ROOT, effective_ceiling, make_retriever, read_evidence


def build(sources, version="v3"):
    retriever = make_retriever(sources)
    evidence = {check.id: retriever(check.question).search() for check in CHECKS}
    return evidence, check_inputs(evidence, version)


class IncrementalResearch(unittest.TestCase):
    def setUp(self):
        self.sources = read_evidence(ROOT / "evidence.tsv")
        _, inputs = build(self.sources)
        self.previous = {"check_inputs": inputs, "source_records": self.sources}

    def test_identical_snapshot_reuses_all_checks(self):
        _, inputs = build(dict(reversed(list(self.sources.items()))))
        plan = plan_refresh(inputs, self.previous)
        self.assertEqual(plan["refresh"], [])
        self.assertEqual(len(plan["reuse"]), 23)

    def test_one_pricing_note_refreshes_only_its_check(self):
        revised = {**self.sources, "S07": {**self.sources["S07"], "body": "Revised public pricing note."}}
        _, inputs = build(revised)
        self.assertEqual(plan_refresh(inputs, self.previous)["refresh"], ["invideo.cost"])
        self.assertEqual(changes_between(self.previous, revised)["modified"], ["S07"])

    def test_withdrawn_launch_note_downgrades_url_claim(self):
        reduced = {sid: note for sid, note in self.sources.items() if sid != "S10"}
        evidence, inputs = build(reduced)
        self.assertEqual(plan_refresh(inputs, self.previous)["refresh"], ["symphony.url"])
        check = next(check for check in CHECKS if check.id == "symphony.url")
        self.assertEqual(effective_ceiling(check, evidence[check.id]), "unknown")
        self.assertEqual(changes_between(self.previous, reduced)["removed"], ["S10"])

    def test_rule_change_invalidates_its_check(self):
        altered = (replace(CHECKS[0], boundary="Changed boundary."), *CHECKS[1:])
        evidence, _ = build(self.sources)
        with patch("refresh.CHECKS", altered):
            inputs = check_inputs(evidence, "v3")
        self.assertEqual(plan_refresh(inputs, self.previous)["refresh"], [CHECKS[0].id])

    def test_scoping_ignores_an_unmapped_source_change(self):
        amended = {**self.sources, "S11": {**self.sources["S11"], "body": "Updated ad aspect ratio."}}
        _, inputs = build(amended)
        self.assertEqual(plan_refresh(inputs, self.previous)["refresh"], [])
        self.assertEqual(changes_between(self.previous, amended)["modified"], ["S11"])

    def test_version_change_invalidates_all_checks(self):
        _, inputs = build(self.sources, "new model/prompt configuration")
        self.assertEqual(len(plan_refresh(inputs, self.previous)["refresh"]), 23)
