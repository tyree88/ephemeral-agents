"""Opt-in protected reads. A missing native extension must fail this suite."""

import json
import unittest
from contextlib import contextmanager
from inspect import isbuiltin
from unittest.mock import patch

import _ephemeral_authorization
from authorization import Authority, MetadataTool
from scenario import LocalWorker, Scenario
from test_authorization import AuthorizationCases, EXAMPLE
from test_broken_sdk import BrokenSDKCases


class NativeTrace:
    @contextmanager
    def trace_native(self):
        evaluate = self.auth._native_evaluate
        self.assertIs(evaluate, _ephemeral_authorization.evaluate)
        self.assertTrue(isbuiltin(evaluate))
        trace = []

        def observe(*args):
            result = evaluate(*args)
            trace.append((args, result))
            return result

        with patch.object(self.auth, "_native_evaluate", observe):
            yield trace


class RustBrokenSDKTests(NativeTrace, BrokenSDKCases, unittest.TestCase):
    engine = "rust"

    def test_cancelled_read_withholds_canary_from_broken_sdk(self):
        with self.trace_native() as trace:
            super().test_cancelled_read_withholds_canary_from_broken_sdk()
        self.assertEqual(
            [(args[0], args[1], args[-1][3], result) for args, result in trace],
            [("invoke", self.a, "active", ("approved", False)),
             ("release", self.a, "cancelled", ("cancelled", False)),
             ("invoke", self.b, "active", ("approved", False)),
             ("release", self.b, "active", ("approved", False))],
        )


class RustAuthorizationTests(NativeTrace, AuthorizationCases, unittest.TestCase):
    def launch(self, alias):
        return LocalWorker()

    def open_authority(self):
        return Authority(self.permissions, self.lab.clock, engine="rust")

    def test_cancellation_during_read_withholds_result(self):
        with self.trace_native() as trace:
            super().test_cancellation_during_read_withholds_result()
        self.assertEqual(
            [(args[0], args[-1][3], result) for args, result in trace],
            [("invoke", "active", ("approved", False)),
             ("release", "cancelled", ("cancelled", False))],
        )

    def test_rust_checks_both_phases_with_only_decision_facts(self):
        handle = self.approval(request_key="sensitive-input")

        def provider(resource, request_id):
            self.lab.now = 1
            return self.lab.metadata(resource, request_id)

        self.tool.provider = provider
        with self.trace_native() as trace:
            self.assertEqual(self.read(handle), {"region": "east"})
        grant = (self.a, self.a, "alpha", "active", 300)
        self.assertEqual(trace, [
            (("invoke", self.a, "metadata.read", "alpha", 0, grant), ("approved", False)),
            (("release", self.a, "metadata.read", "alpha", 1, grant), ("approved", False)),
        ])
        self.assertEqual(len(self.lab.calls), 1)

    def test_deadline_trace_matches_python(self):
        def exercise(auth, lab):
            tool = MetadataTool(auth, self.host.verify, lab.metadata)
            handle = auth.approve(self.owner, **dict(EXAMPLE, duration=10))
            message = dict(handle=handle, action="metadata.read", resource="alpha")
            observations = []
            for now, caller in [(9, self.a), (10, self.b), (10, self.a), (10, self.a)]:
                lab.now = now
                try:
                    reply = self.host.worker(caller).invoke(tool, message)
                except PermissionError as error:
                    reply = str(error)
                observations.append((reply, len(lab.calls)))

            # Normalize only random IDs. Preserve correlations across both phases.
            ids = {}
            events = []
            for event in auth.events:
                self.assertEqual(event["assignment"], auth.events[0]["assignment"])
                index = ids.setdefault(event["request_id"], len(ids))
                events.append(dict(event, request_id=index, assignment="same"))
            self.assertEqual([(target, ids[key]) for target, key in lab.calls], [("alpha", 1)])
            return observations, events

        with self.trace_native() as trace:
            rust = exercise(self.auth, self.lab)
        lab = Scenario()
        self.assertEqual(rust, exercise(Authority(self.permissions, lab.clock), lab))
        self.assertEqual([(args[-1][3], result) for args, result in trace], [
            ("active", ("approved", False)), ("active", ("approved", False)),
            ("active", ("wrong_worker", False)), ("active", ("expired", True)),
            ("expired", ("expired", False)),
        ])
        self.assertEqual(rust[0], [
            ({"region": "east"}, 1), ("Access denied", 1),
            ("Access denied", 1), ("Access denied", 1),
        ])

    def test_failed_decision_never_retries_or_discloses(self):
        handle = self.approval()
        evaluate = self.auth._native_evaluate
        for phase in ("invoke", "release"):
            for bad in (
                RuntimeError("sensitive-error"), None, "approved", ("approved", 0),
                ("approved", True), ("expired", True), ("sensitive-error", False),
                ("cancelled", False), ("completed", False), ("expired", False),
            ):
                with self.subTest(phase=phase, bad=bad):
                    def faulty(current, *facts):
                        if current != phase:
                            return evaluate(current, *facts)
                        if isinstance(bad, Exception):
                            raise bad
                        return bad

                    before = len(self.lab.calls)
                    with patch.object(self.auth, "_native_evaluate", side_effect=faulty) as native:
                        with self.assertRaisesRegex(PermissionError, "^Access denied$"):
                            self.read(handle)
                    self.assertEqual(len(self.lab.calls) - before, int(phase == "release"))
                    self.assertEqual(native.call_count, 1 if phase == "invoke" else 2)
                    event = self.auth.events[-1]
                    self.assertEqual(event["phase"], phase)
                    self.assertEqual(event["reason"], "authority_unavailable")
                    self.assertEqual(self.read(handle), {"region": "east"})
        self.assertNotIn("sensitive-error", json.dumps(self.auth.events))

    def test_specialist_launch_and_bind_stay_on_python(self):
        handle = self.approval()
        with self.trace_native() as trace:
            for phase in ("launch", "bind"):
                self.auth.authorize(self.a, handle, "metadata.read", "alpha", "test", phase)
                with self.assertRaises(PermissionError):
                    self.auth.authorize(self.b, handle, "metadata.read", "alpha", "test", phase)
        self.assertEqual(trace, [])

    def test_inconsistent_native_allow_cannot_widen_scope(self):
        handle = self.approval(duration=10)
        with patch.object(self.auth, "_native_evaluate", return_value=("approved", False)):
            self.denied(handle, resource="beta")
            self.denied(handle, action="write")
            self.denied(handle, caller=self.b)
            self.denied("unknown")
            self.lab.now = 10
            self.denied(handle)
        self.assertEqual([e["reason"] for e in self.auth.events[1:]],
                         ["authority_unavailable"] * 5)

    def test_stale_native_allow_cannot_release_after_cancellation(self):
        handle = self.approval()

        def provider(resource, request_id):
            self.auth.close(self.owner, handle, "cancelled")
            return self.lab.metadata(resource, request_id)

        self.tool.provider = provider
        with patch.object(self.auth, "_native_evaluate", return_value=("approved", False)):
            with self.assertRaisesRegex(PermissionError, "^Access denied$"):
                self.read(handle)
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.auth.events[-1]["phase"], "release")
        self.assertEqual(self.auth.events[-1]["reason"], "authority_unavailable")
