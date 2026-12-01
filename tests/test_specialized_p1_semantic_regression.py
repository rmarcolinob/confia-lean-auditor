import unittest

from confia_lean_auditor.tme.registry import audit_tme
from confia_lean_auditor.tme.accepted_audit import pauta_for
from confia_lean_auditor.semantic_policy.tme import apply


class SpecializedP1Regression(unittest.TestCase):

    def baseline(self, text):
        return audit_tme(
            "TME2026P1",
            {"a": text},
            solution_id="regression-p1",
            use_lean=False,
        )

    def semantic(self, text, provider):
        bridge, _ = self.baseline(text)
        _, result = apply(
            pauta_for("TME2026P1"),
            bridge,
            text,
            "Problema TME2026P1",
            provider=provider,
            item_sources={"a": text},
        )
        return result

    def test_resposta_alheia_zero(self):
        text = "43x+54=30"
        calls = []

        def provider(request):
            calls.append(request["criterion"]["id"])
            return {
                "decision": "not_met",
                "justification": (
                    "Não identifica 137 nem apresenta "
                    "a operação solicitada."
                ),
                "quotes": [text],
            }

        result = self.semantic(text, provider)
        item = result.items[0]

        self.assertEqual(item.status, "decided")
        self.assertEqual(item.points_awarded, 0)
        self.assertEqual(calls, ["a.identifies_137"])
        self.assertTrue(all(
            i.status != "decided" for i in result.items[1:]
        ))

    def test_resposta_correta(self):
        _, result = self.baseline("731-137=594")
        self.assertEqual(result.items[0].points_awarded, 3)
        self.assertEqual(result.items[0].status, "decided")

    def test_erro_aritmetico(self):
        _, result = self.baseline("731-137=593")
        self.assertEqual(result.items[0].points_awarded, 2)
        self.assertEqual(result.items[0].status, "decided")

    def test_abstencao_nao_vira_zero_decidido(self):
        def provider(request):
            return {
                "decision": "review",
                "justification": "Evidência inconclusiva.",
                "quotes": [],
            }

        result = self.semantic("43x+54=30", provider)
        self.assertNotEqual(result.items[0].status, "decided")
        self.assertTrue(result.items[0].needs_review)


if __name__ == "__main__":
    unittest.main()
