import ssl
import unittest

from peer import Peer, WORKLOADS, matches


class IdentityTests(unittest.TestCase):
    def test_distinct_workloads(self):
        a = Peer(WORKLOADS["worker-a"], expected="worker-a")
        self.addCleanup(a.close)
        b = Peer(WORKLOADS["worker-b"], expected="worker-b")
        self.addCleanup(b.close)
        self.assertTrue(a.proves(a.channel))
        self.assertTrue(b.proves(b.channel))
        self.assertFalse(matches(a.channel, b.role))
        self.assertFalse(a.proves(b.channel))

    def test_unexpected_identity(self):
        with self.assertRaises(PermissionError):
            Peer(WORKLOADS["worker-b"], expected="worker-a")

    def test_missing_certificate(self):
        with self.assertRaises(ssl.SSLError):
            Peer(WORKLOADS["worker-a"], expected="worker-a", present=False)

    def test_untrusted_issuer(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            Peer(WORKLOADS["worker-a"], expected="worker-a", trust=False)
