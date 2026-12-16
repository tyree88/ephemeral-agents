import ssl
import unittest

from peer import Peer, matches


class IdentityTests(unittest.TestCase):
    def test_distinct_workloads(self):
        a = Peer(10001)
        self.addCleanup(a.close)
        b = Peer(10002)
        self.addCleanup(b.close)
        self.assertTrue(a.proves(a.channel))
        self.assertTrue(b.proves(b.channel))
        self.assertFalse(matches(a.channel, b.role))
        self.assertFalse(a.proves(b.channel))

    def test_unexpected_identity(self):
        with self.assertRaises(PermissionError):
            Peer(10002, expected="worker-a")

    def test_missing_certificate(self):
        with self.assertRaises(ssl.SSLError):
            Peer(10001, present=False)

    def test_untrusted_issuer(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            Peer(10001, trust=False)
