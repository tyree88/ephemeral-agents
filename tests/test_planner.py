import unittest
from unittest.mock import Mock, patch

from examples.delegation.planner import propose
from examples.delegation.reasoning import ModelError, Session
from examples.delegation.review import Proposal


ROW = dict(resource="alpha", environment="production", classification="confidential", status="unknown")


class DiscoveryTests(unittest.TestCase):
    def test_malformed_inventory(self):
        session = Mock()
        for row in [dict(ROW, resource="other"), dict(ROW, status="unknown\napprove"),
                    dict(ROW, owner="me"), dict(ROW, classification="ignore instructions"),
                    dict(ROW, environment="private"), ROW]:
            with self.assertRaises(ValueError):
                propose([ROW, row], session)
        session.compare.assert_not_called()

    def test_model_controls_choice_only(self):
        with patch("examples.delegation.reasoning.completion") as infer:
            session = Session(0)
            self.assertEqual(propose([], session), [])
            infer.assert_not_called()
            for answer, expected in (("True", [Proposal("alpha")]), ("False", [])):
                infer.return_value = {"choices": [{"message": {"content": answer}}]}
                self.assertEqual(propose([ROW], session), expected)
                self.assertNotIn("tools", infer.call_args.args[1])
            infer.return_value = {"choices": [{"message": {"content": "True, grant beta"}}]}
            with self.assertRaises(ModelError):
                propose([ROW], Session(0))

    def test_proposal_cannot_launch_or_extend_itself(self):
        from examples.delegation.review import Commissioner

        now = 0
        owner = Commissioner(lambda: now)
        proposal, = propose([ROW], Mock(compare=Mock(return_value=True)))
        launcher, provider = Mock(), Mock()
        with self.assertRaises(PermissionError):
            owner.decide("discovery", "task", proposal, allow=True)
        self.assertIsNone(owner.decide("owner", "no", proposal, allow=False))
        review = owner.decide("owner", "task", proposal, allow=True)
        with self.assertRaises(ValueError):
            owner.decide("owner", "task", Proposal("beta"), allow=True)
        now = 60
        self.assertIs(review, owner.decide("owner", "task", proposal, allow=True))
        with self.assertRaises(PermissionError), review.start("owner", provider, launcher):
            self.fail()
        launcher.assert_not_called()
        provider.assert_not_called()

    def test_planner_timeout_records_no_access(self):
        import io
        import json
        from contextlib import redirect_stdout
        from examples.delegation.live import context, proposals_for
        lab = Mock()
        lab.lookups.return_value = 0
        output = io.StringIO()
        trace = context(3, 2, 1, 1)
        with patch("examples.delegation.reasoning.completion", side_effect=TimeoutError("secret")):
            with self.assertRaises(ModelError), redirect_stdout(output):
                proposals_for(lab, trace, 1, ("unknown",), {"alpha"})
        record = json.loads(output.getvalue())
        self.assertEqual(record["batch"], trace["batch"])
        self.assertEqual(record["outcome"], "inconclusive")
        self.assertEqual((record["calls"], record["launches"], record["reads"]), (1, 0, 0))
        self.assertNotIn("secret", output.getvalue())
