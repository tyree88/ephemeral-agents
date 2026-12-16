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
                self.session.select("alpha")

    def test_boolean_only(self):
        for content, expected in (("True", True), ("False", False)):
            self.infer.return_value = response(content=content)
            self.assertIs(self.session.compare("east", "east"), expected)
        for answer in (response(content="True: private"), selection(), response(content=1)):
            self.infer.return_value = answer
            with self.assertRaises(ModelError):
                self.session.compare("east", "east")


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
