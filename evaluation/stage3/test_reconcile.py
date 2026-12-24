import unittest
from evaluation.stage3.reconcile import acknowledge, match_receipts


class ReconciliationTests(unittest.TestCase):
    def test_private_receipts_must_match_with_multiplicity_and_owner(self):
        self.assertEqual(match_receipts(["abcd"],[("ab-cd","q")],"q"), {"abcd"})
        for rows in ([],[("ab-cd","l")],[("ab-cd","q")]*2,[("1234","q")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                match_receipts(["abcd"],rows,"q")

    def test_wrong_private_receipt_leaves_checkpoint_intact(self):
        ids=dict(agent_id="q",request_id="abcd")
        feedback=dict(success=True,reason="Arrived")
        packet=dict(observe=ids,command=ids,result=ids,feedback=feedback)
        state=dict(completed=["abcd"],agents=[dict(id="q",outbox=packet,feedback=feedback)])
        with self.assertRaises(ValueError):
            acknowledge(state,{"q":set(),"l":{"abcd"}},{"q":3})
        fixed=acknowledge(state,{"q":{"abcd"}},{"q":3})
        self.assertEqual(fixed["completed"],state["completed"])
        self.assertEqual(fixed["agents"][0]["outbox"],{})
        self.assertEqual(state["agents"][0]["outbox"],packet)
        self.assertEqual(acknowledge(fixed,{},{}),fixed)
