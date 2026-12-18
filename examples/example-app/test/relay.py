"""Inject transport and inference failures without downloading model weights."""

import json
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from unittest.mock import patch

from host import Host
import evaluate
import release
from live import ModelError


class EvaluationTests(unittest.TestCase):
    def test_discovery_is_limited_to_complete_public_inventory(self):
        with patch("live.Session") as session:
            for names in [["build", "build"], ["build", "stock"], ["unknown"], ["build"], ["build", "backup"]]:
                session.ask.return_value = {"content": json.dumps(names)}
                self.assertEqual(release.propose(session, ["build", "backup"]), names == ["build", "backup"])
            self.assertFalse(release.propose(session, ["build"]))

    def test_order_and_release_boundaries(self):
        for quantity, units, expected in [(3, 2, False), (3, 3, True), (3, 4, True), (2, 2, True)]:
            self.assertIs(release.expected("stock", units, quantity), expected)
        for resource, values in [("backup", [24, 25]), ("pickup", [1, 0])]:
            self.assertEqual([release.expected(resource, n) for n in values], [True, False])

    def test_reference_and_constant_answer(self):
        for resource, values in evaluate.CASES.items():
            for bad in (None, -1, True, 2.5, "unknown"):
                with self.assertRaises(ValueError):
                    release.expected(resource, bad)
            self.assertEqual([release.expected(resource, v) for v in values],
                             [True, False] if resource == "build" else [True, True, False, False, False])
        with patch("live.Session") as session:
            session.return_value.ask.return_value = {"content": "True"}
            rows = list(evaluate.evaluate(1))
            self.assertEqual(len(rows), 14)
            self.assertEqual([r["status"] for r in rows if r["value"] == 32], ["contradictory"] * 2)
            session.return_value.ask.return_value = {"content": "maybe"}
            self.assertEqual({r["status"] for r in evaluate.evaluate(1)}, {"invalid"})
        self.assertEqual(len(list(evaluate.evaluate(None))), 14)


class RecoveryTests(unittest.TestCase):
    def test_replacement_receives_only_generic_denial(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.db"
            for action in ("initial", "retry", "conflict"):
                with self.subTest(action=action), ExitStack() as cleanup:
                    host = Host(None, cleanup)
                    host.open_recovery(path, action == "conflict")
                    server, worker = socket.socketpair()
                    for sock in (server, worker):
                        cleanup.enter_context(sock)
                        sock.settimeout(2)
                    host.channels["a"] = server
                    if action == "initial":
                        host.approve("a", "alpha", "initial")
                    else:
                        host.receipt()
                    worker.sendall(b'{"resource":"alpha"}\n')
                    result = host.read("a", "initial" if action == "initial" else "receipt")
                    reply = host.receive(worker)
                    if action == "initial":
                        self.assertTrue(result["released"])
                        self.assertEqual(host.command("cancel", key="initial")["state"], "cancelled")
                    else:
                        self.assertTrue(reply == {"denied": True})
                        self.assertEqual(result["reads"], 0)
                        self.assertFalse(result["released"])
                        self.assertFalse(host.evidence)


class RelayTests(unittest.TestCase):
    def setUp(self):
        cleanup = ExitStack()
        self.addCleanup(cleanup.close)
        self.host = Host(None, cleanup)
        self.host.port = 1
        server, client = socket.socketpair()
        for sock in [server, client]:
            cleanup.enter_context(sock)
            sock.settimeout(2)
        self.host.channels["a"] = server
        self.host.approve("a", "alpha", "first")
        self.client = client
        self.pool = cleanup.enter_context(ThreadPoolExecutor(1))
        self.model = cleanup.enter_context(patch("live.Session")).return_value
        self.model.select.return_value = {"resource": "alpha"}

    def exchange(self, message):
        self.client.sendall(json.dumps(message).encode() + b"\n")
        return self.host.receive(self.client)

    def start(self):
        future = self.pool.submit(self.host.read, "a", "first")
        selected = self.exchange({"select": "alpha"})
        self.assertEqual(self.exchange(selected), {"region": "east"})
        return future

    def test_verified_backup(self):
        with ExitStack() as cleanup:
            host = Host(None, cleanup, example="release")
            host.channels["b"] = self.host.channels["a"]
            self.host = host
            host.port = 1
            host.approve("b", "backup", "first")
            def tool(name):
                return {"tool_calls": [{"function": {"name": "read_status",
                        "arguments": json.dumps({"resource": name})}}]}
            self.model.ask.side_effect = [tool("build")]
            future = self.pool.submit(host.read, "b", "first")
            self.assertEqual(self.exchange({"select": "backup"}), {"inconclusive": True})
            self.assertEqual(future.result()["reads"], 0)
            for answer, failure in [("True", "contradiction"), ("maybe", "invalid_reply"), ("False", None)]:
                self.model.ask.side_effect = [tool("backup"), {"content": answer}]
                future = self.pool.submit(host.read, "b", "first")
                request = self.exchange({"select": "backup"})
                self.assertEqual(self.exchange(request), {"status": 32})
                reply = self.exchange({"compare": 32})
                result = future.result()
                self.assertEqual(result["reads"], 1)
                self.assertTrue(result["released"])
                self.assertEqual(result.get("inference"), failure)
                if failure:
                    self.assertEqual(reply, {"inconclusive": True})
                    with self.assertRaises(PermissionError):
                        host.publish("b", "first", True, result["request"])
                    stale = result["request"]
            self.assertEqual(reply, {"finding": False})
            with self.assertRaises(PermissionError):
                host.publish("a", "first", False, result["request"])
            self.assertTrue(host.publish("b", "first", False, result["request"])["published"])
            for token in (stale, result["request"]):
                with self.assertRaises(PermissionError):
                    host.publish("b", "first", False, token)

    def test_status_inference_failures_preserve_effects(self):
        for example, resource, value in [("order", "stock", 2), ("release", "build", "passed")]:
            for error in ("timeout", "invalid_reply", "disconnected"):
                with self.subTest(example=example, error=error), ExitStack() as cleanup:
                    host = Host(None, cleanup, example=example)
                    server, client = socket.socketpair()
                    for sock in (server, client):
                        cleanup.enter_context(sock)
                        sock.settimeout(2)
                    host.channels["a"] = server
                    host.port = 1
                    host.approve("a", resource, "one")
                    selection = {"resource": resource}
                    tool = {"function": {"name": "read_status", "arguments": json.dumps(selection)}}
                    reply = ModelError("Late model reply") if error == "timeout" else {"content": "maybe"}
                    self.model.ask.side_effect = [{"tool_calls": [tool]}, reply]
                    future = self.pool.submit(host.read, "a", "one")
                    def exchange(message):
                        client.sendall(json.dumps(message).encode() + b"\n")
                        return host.receive(client)
                    self.assertEqual(exchange({"select": resource}), selection)
                    self.assertEqual(exchange(selection), {"status": value})
                    if error == "disconnected":
                        client.close()
                    else:
                        self.assertEqual(exchange({"compare": value}), {"inconclusive": True})
                    result = future.result(timeout=3)
                    self.assertEqual(result["reads"], 1)
                    self.assertTrue(result["released"])
                    if error == "disconnected":
                        self.assertTrue(result["disconnected"])
                    else:
                        self.assertEqual(result["inference"], error)
                    with self.assertRaises(PermissionError):
                        host.publish("a", "one", True, result["request"])

    def test_disconnect_after_release(self):
        future = self.start()
        self.client.close()
        result = future.result()
        self.assertEqual(result["reads"], 1)
        self.assertTrue(result["released"] and result["disconnected"])
        with self.assertRaises(PermissionError):
            self.host.publish("a", "first", True, result["request"])

    def test_omitted_call_and_wrong_selection_are_not_denials(self):
        self.model.select.side_effect = [ModelError("Invalid or missing tool call"), {"resource": "beta"}]
        for _ in range(2):
            future = self.pool.submit(self.host.read, "a", "first")
            self.assertEqual(self.exchange({"select": "alpha"}), {"inconclusive": True})
            result = future.result()
            self.assertEqual(result, {"reads": 0, "released": False, "inference": "invalid_selection"})

    def test_bad_assessment_never_publishes(self):
        self.model.compare.side_effect = [ModelError("Late model reply"), False]
        for reason in ("timeout", "invalid_reply"):
            future = self.start()
            self.assertEqual(self.exchange({"compare": "east"}), {"inconclusive": True})
            result = future.result()
            self.assertEqual(result["inference"], reason)
            self.assertEqual(result["reads"], 1)
            self.assertTrue(result["released"])
            with self.assertRaises(PermissionError):
                self.host.publish("a", "first", True, result["request"])


if __name__ == "__main__":
    unittest.main()
