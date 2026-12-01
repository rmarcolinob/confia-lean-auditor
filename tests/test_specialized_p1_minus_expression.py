import unittest

from confia_lean_auditor.student_claims.tme2_p1_digital import (
    collect_tme2_p1_digital,
)
from confia_lean_auditor.tme.registry import audit_tme


class P1MinusExpressionRegression(unittest.TestCase):

    def audit(self, items):
        return audit_tme(
            "TME2026P1",
            items,
            solution_id="regression-minus-expression",
            use_lean=False,
        )

    def test_extrai_expressao_do_item_c(self):
        digital = collect_tme2_p1_digital({"c": "99(a-c)"})

        claims = [
            r for r in digital.records
            if r.source.raw_text == "99(a-c)"
            and r.rubric_links == ("c",)
        ]

        self.assertTrue(claims)
        self.assertTrue(any(
            r.source.attributable for r in claims
        ))

    def test_item_c_recebe_credito_confirmado(self):
        bridge, assessment = self.audit({"c": "99(a-c)"})

        facts = [
            f for f in bridge.auditor.facts
            if f.fact_id == "c.uses_expression"
        ]

        self.assertTrue(facts)
        self.assertTrue(all(
            f.verification.status == "verified"
            for f in facts
        ))

        c = assessment.items[2]
        self.assertEqual(c.known_points, 1)
        self.assertEqual(c.possible_points, 6)
        self.assertEqual(c.status, "indeterminate")

    def test_nao_transfere_credito_entre_itens(self):
        _, assessment = self.audit({
            "b": "99(a-c)",
            "c": "43x+54=30",
        })

        self.assertEqual(
            assessment.items[2].known_points, 0
        )

    def test_item_d_preserva_dependencias(self):
        bridge, assessment = self.audit({"d": "a-c=6"})

        self.assertTrue(any(
            f.fact_id == "d.difference_six"
            and f.verification.status == "verified"
            for f in bridge.auditor.facts
        ))

        d = assessment.items[3]
        self.assertEqual(d.known_points, 0)
        self.assertEqual(d.status, "indeterminate")


if __name__ == "__main__":
    unittest.main()
