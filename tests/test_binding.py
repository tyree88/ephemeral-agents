"""Binding must survive neither an ambiguous proof nor a change of execution."""

import unittest

from scenario import Host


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
