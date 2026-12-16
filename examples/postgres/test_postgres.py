import unittest
from contextlib import ExitStack

from fixture import docker, fixture
from gateway import Gateway


class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.lab = stack.enter_context(fixture())
        cls.gateway = Gateway(cls.lab.reader, lambda: cls.now)
        stack.callback(cls.gateway.host.close)
        cls.a = cls.gateway.host.start("a")
        cls.b = cls.gateway.host.start("b")
        cls.now = 0

    def read(self, worker, handle, resource="alpha"):
        args = worker.exchange({"resource": resource})
        return worker.exchange(self.gateway.invoke(worker.channel, handle, args))

    def test_isolation(self):
        ip = docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                    self.lab.db)
        self.assertTrue(ip)
        self.assertTrue(self.a.exchange({"probe": ip}))
        self.assertEqual(self.read(self.a, self.gateway.approve("a", "control")), {"region": "east"})

    def test_identity(self):
        handle = self.gateway.approve("a", "identity")
        before = self.lab.lookups()
        with self.assertRaises(PermissionError):
            self.read(self.b, handle)
        with self.assertRaises(PermissionError):
            self.gateway.invoke(None, handle, {"resource": "alpha"})
        with self.assertRaises(PermissionError):
            self.gateway.invoke(self.b.channel, handle, {"resource": "alpha", "worker": "a"})
        peer = self.gateway.host.start("replacement")
        with self.assertRaises(PermissionError):
            self.read(peer, handle)
        self.assertEqual(self.lab.lookups(), before)
        self.assertEqual(self.read(peer, self.gateway.approve("replacement", "fresh")), {"region": "east"})
