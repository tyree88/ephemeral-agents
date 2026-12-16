import unittest

from peer import Peer
from test_authorization import AuthorizationCases


class SpireTests(AuthorizationCases, unittest.TestCase):
    def setUp(self):
        uids = iter((10001, 10002))
        self.launch = lambda: Peer(next(uids))
        super().setUp()
