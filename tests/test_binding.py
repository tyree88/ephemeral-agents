"""Binding must survive neither an ambiguous proof nor a change of execution."""

import json
import unittest

from authorization import Authority, MetadataTool
from scenario import Scenario

from workers import Host


class Proof:
    workload = "specialist"

    def __init__(self):
        self.instance_id = object()
        self.channel = object()

    def proves(self, channel):
        return channel is self.channel

    def close(self):
        self.channel = None


class BindingTests(unittest.TestCase):
    def test_ambiguous_and_replaced_instance(self):
        host = Host(lambda _: Proof())
        self.addCleanup(host.close)
        original = host.start("worker-a")
        peer = host.start("worker-b")
        self.assertEqual(original.workload, peer.workload)
        self.assertEqual(host.verify(original.channel), "worker-a")
        peer.channel = original.channel
        self.assertIsNone(host.verify(original.channel))
        host.unbind("worker-b")
        original.instance_id = object()
        self.assertIsNone(host.verify(original.channel))
        host.unbind("worker-a")
        with self.assertRaises(ValueError):
            host.start("worker-a")
        replacement = host.start("worker-c")
        self.assertEqual(host.verify(replacement.channel), "worker-c")
        self.assertIsNone(host.verify(original.channel))

    def test_replacement_of_same_workload_needs_its_own_approval(self):
        lab = Scenario()
        host = Host(lambda _: Proof())
        self.addCleanup(host.close)
        a, b = lab.workers
        original = host.start(a)
        auth = Authority({(lab.owner, alias, "alpha") for alias in (a, b)}, lab.clock)
        tool = MetadataTool(auth, host.verify, lab.metadata)

        def approve(alias, key):
            return auth.approve(lab.owner, worker=alias, recipient=alias,
                                action="metadata.read", resource="alpha",
                                duration=10, request_key=key)

        def read(worker, token):
            return tool.invoke(worker.channel, {
                "action": "metadata.read", "resource": "alpha", "handle": token,
            })

        key = "first-request"
        handle = approve(a, key)
        reference = auth.events[-1]["assignment"]
        self.assertTrue(reference)
        for token in (key, reference):
            with self.assertRaises(PermissionError):
                read(original, token)
        self.assertEqual(read(original, handle), {"region": "east"})
        host.retire(a)
        replacement = host.start(b)
        self.assertEqual(original.workload, replacement.workload)
        self.assertNotEqual(original.instance_id, replacement.instance_id)
        with self.assertRaises(ValueError):
            approve(b, key)
        for token in (handle, reference, key):
            with self.assertRaises(PermissionError):
                read(replacement, token)
        self.assertEqual(len(lab.calls), 1)
        fresh = approve(b, "fresh-request")
        self.assertNotEqual(reference, auth.events[-1]["assignment"])
        self.assertEqual(read(replacement, fresh), {"region": "east"})
        self.assertEqual(len(lab.calls), 2)
        for secret in (key, "fresh-request", handle, fresh):
            self.assertNotIn(secret, json.dumps(auth.events))
