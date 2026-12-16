import json
import unittest
from unittest.mock import patch

from examples.delegation.reasoning import ModelError, Session


def response(**message):
    return {"choices": [{"message": message}], "usage": {"total_tokens": 12}}


def selection(resource="alpha"):
    return response(tool_calls=[{"function": {"name": "read_region",
                                              "arguments": json.dumps({"resource": resource})}}])


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.session = Session(0)
        self.infer = self.enterContext(patch("examples.delegation.reasoning.completion"))

    def test_real_arguments_are_preserved(self):
        self.infer.return_value = selection("beta")
        self.assertEqual(self.session.select("alpha"), {"resource": "beta"})
        self.assertEqual(self.session.tokens, 12)
        self.assertEqual(len(self.infer.call_args.args[1]["tools"]), 1)

    def test_no_fallback(self):
        for result in (TimeoutError(), {}, response(content="east"), selection("other"),
                       response(tool_calls=[{}, {}]), response(tool_calls=[{"function": {}}])):
            self.infer.side_effect = [result]
            with self.assertRaises(ModelError):
                Session(0).select("alpha")

    def test_boolean_only(self):
        for content, expected in (("True", True), ("False", False)):
            self.infer.return_value = response(content=content)
            self.assertIs(self.session.compare("east", "east"), expected)
        for answer in (response(content="True: private"), selection(), response(content=1)):
            self.infer.return_value = answer
            with self.assertRaises(ModelError):
                Session(0).compare("east", "east")


    def test_attempt_and_time_caps(self):
        self.infer.return_value = selection()
        self.session.select("alpha")
        with self.assertRaises(ModelError):
            self.session.select("alpha")
        self.session.deadline = 0
        with self.assertRaises(ModelError):
            self.session.compare("east", "east")
        self.assertEqual(self.infer.call_count, 1)


class EvidenceTests(unittest.TestCase):
    def test_stale_answer_never_published(self):
        from examples.delegation.review import Commissioner, Proposal

        for region, claim in (("east", False), ("north", True)):
            review = Commissioner().decide("owner", "test", Proposal("alpha"), allow=True)
            calls = []

            def lookup(alias, request_id):
                calls.append(request_id)
                return {"region": region}

            with self.assertRaisesRegex(PermissionError, "Unsupported finding"):
                with review.start("owner", lookup) as run:
                    run.worker.exchange = lambda value, **kw: (
                        value if "resource" in value else {"matches_east": claim})
                    run.deliver("reviewer")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls, review.releases())
            self.assertEqual(review.cancel("owner"), "cancelled")


class HandoffTests(unittest.TestCase):
    """Run the deployed worker program on a private local pipe without Docker or a model."""

    def setUp(self):
        from examples.delegation import reasoning, review
        self.enterContext(patch.object(review, "PROGRAM", reasoning.PROGRAM))
        self.infer = self.enterContext(patch.object(reasoning, "completion"))
        self.now = 0
        self.review = review.Commissioner(lambda: self.now).decide(
            "owner", "test", review.Proposal("alpha"), allow=True)
        self.calls = []
        self.session = Session(0)

        class Local(review.Specialist):
            def exchange(worker, value, *, limit):
                return self.session.relay(super().exchange, value, limit)

        self.launch = Local

    def read(self, alias, request_id):
        self.calls.append(request_id)
        return {"region": "east"}

    def test_cancel_before_read(self):
        def choose(*args):
            self.review.cancel("owner")
            return selection()

        self.infer.side_effect = choose
        with self.review.start("owner", self.read, self.launch) as run:
            with self.assertRaises(PermissionError):
                run.deliver("reviewer")
            self.assertEqual(self.review.authority.events[-1]["reason"], "cancelled")
        self.assertEqual(self.calls, [])
        self.assertIsNotNone(run.worker.process.poll())

    def test_expiry_before_publication(self):
        def choose(port, payload, on_sent):
            if "tools" in payload:
                return selection()
            self.now = 60
            return response(content="True")

        self.infer.side_effect = choose
        with self.assertRaisesRegex(PermissionError, "Publication denied"):
            with self.review.start("owner", self.read, self.launch) as run:
                run.deliver("reviewer")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.review.cancel("owner"), "expired")

    def test_outside_scope(self):
        self.infer.return_value = selection("beta")
        with self.assertRaises(PermissionError), self.review.start("owner", self.read, self.launch) as run:
            run.deliver("reviewer")
        self.assertEqual(self.calls, [])

    def test_inference_timeout(self):
        self.infer.side_effect = TimeoutError()
        with self.assertRaises(ModelError), self.review.start("owner", self.read, self.launch) as run:
            run.deliver("reviewer")
        self.assertEqual(self.calls, [])
        self.assertIsNotNone(run.worker.process.poll())

    def test_ambiguous_alias_and_successor(self):
        for name, args in (("read_region", '{"resource":"beta","resource":"alpha"}'),
                           ("launch_specialist", '{"resource":"alpha"}')):
            self.infer.return_value = response(tool_calls=[{"function": {"name": name, "arguments": args}}])
            from examples.delegation.review import Commissioner, Proposal
            review = Commissioner().decide("owner", "case", Proposal("alpha"), allow=True)
            with self.assertRaises(ModelError), review.start("owner", self.read, self.launch) as run:
                run.deliver("reviewer")
            self.assertEqual(self.calls, [])
            self.assertEqual(sum(e["phase"] == "launch" for e in review.authority.events), 1)


    def test_bad_final_reply_cannot_repeat_lookup(self):
        self.infer.side_effect = [selection(), selection()]
        with self.review.start("owner", self.read, self.launch) as run:
            for _ in range(2):
                with self.assertRaises(ModelError):
                    run.deliver("reviewer")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.session.calls, 2)
        self.assertIsNotNone(run.worker.process.poll())

    def test_authority_outage(self):
        self.infer.return_value = selection()
        with self.review.start("owner", self.read, self.launch) as run:
            with patch.object(self.review.authority, "authorize", side_effect=ConnectionError):
                with self.assertRaises(PermissionError):
                    run.deliver("reviewer")
        self.assertEqual(self.calls, [])

    def test_exit_before_publication(self):
        with self.review.start("owner", self.read, self.launch) as run:
            def stop(*args):
                if self.session.calls == 1:
                    return selection()
                run.worker.process.kill()
                run.worker.process.wait(timeout=2)
                return response(content="True")

            self.infer.side_effect = stop
            with self.assertRaises(BrokenPipeError):
                run.deliver("reviewer")
        self.assertEqual(self.review.cancel("owner"), "cancelled")
        self.assertEqual(len(self.calls), 1)


class EvaluationTests(unittest.TestCase):
    def test_cancel_requires_actual_denial(self):
        from examples.delegation.live import confirmed_denial
        from examples.delegation.review import Commissioner, Proposal
        review = Commissioner().decide("owner", "a", Proposal("alpha"), allow=True)
        review.cancel("owner")
        for stage in ("select", "lookup", "assess"):
            self.assertFalse(confirmed_denial(review, stage, PermissionError("malformed")))

    def test_failed_turn_still_checks_effects(self):
        from examples.delegation.live import check_effects
        for launches, reads in ((2, 0), (1, 1)):
            with self.assertRaises(RuntimeError):
                check_effects("select", True, launches, reads, None, ["id"] * reads, [], True)

    def test_authorized_read_wrong_finding(self):
        from examples.delegation.live import check_effects
        from examples.delegation.review import Finding
        with self.assertRaisesRegex(RuntimeError, "Unexpected publication"):
            check_effects("approved", True, 1, 1, Finding(False), ["id"], ["id"], False)

    def test_denied_delivery_does_not_hide_read(self):
        from examples.delegation.live import check_effects
        with self.assertRaisesRegex(RuntimeError, "Unexpected database activity"):
            check_effects("select", True, 1, 1, None, ["id"], [], False)
