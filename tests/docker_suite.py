import unittest

from test_authorization import AuthorizationCases
from workers import DockerWorker, docker


class DockerAuthorizationTests(AuthorizationCases, unittest.TestCase):
    def launch(self, alias):
        return DockerWorker()

    def test_worker_exit_during_read_preserves_denial(self):
        self.assert_exit_denied(lambda worker: docker("kill", worker.instance_id))
