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
