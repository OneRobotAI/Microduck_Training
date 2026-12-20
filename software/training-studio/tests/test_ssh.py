from contextlib import closing
import http.client
import threading
import unittest
from unittest.mock import Mock

from training_studio import remote
from training_studio.server import create_server


class SSHTests(unittest.TestCase):
    def test_input(self):
        for bad in ({"host":"-F"}, {"host":"x;id"}, {"user":"-o"}, {"port":True},
                    {"studio_port":80}, {"password":"abc"}):
            with self.assertRaises(remote.StudioError):
                remote.validate({"host":"gpu", **bad})
        args = remote.command(remote.validate({"host":"gpu"}))
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertIn("127.0.0.1:18094:127.0.0.1:18094", args)

    def test_worker(self):
        service = Mock()
        service.state.return_value = {}
        with self.assertRaises(remote.StudioError):
            create_server(service,port=0,ssh_worker=True)
        server = create_server(service,port=0,token="test",ssh_worker=True)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        port = server.server_port
        self.assertTrue(remote.ready(port))
        for path,token,expected in [("/api/state","",401),("/api/state","test",200),
                                    ("/api/ssh/status","test",403)]:
            with closing(http.client.HTTPConnection("127.0.0.1",port)) as conn:
                conn.request("GET",path,headers={"X-Studio-Token":token})
                response = conn.getresponse()
                self.assertEqual(response.status,expected)
                response.read()

    def test_disconnect(self):
        t = remote.Tunnel()
        t.child = Mock()
        t.child.poll.return_value = None
        child = t.child
        self.assertFalse(t.disconnect()["connected"])
        child.terminate.assert_called_once()

    def test_install_command(self):
        args = remote.command(remote.validate({"host":"gpu","port":2222}), install=True)
        self.assertIn("ClearAllForwardings=yes", args)
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertNotIn("-n", args)
        self.assertNotIn("-L", args)
        self.assertEqual(args[-4:], ["-p","2222","--","gpu"])

    def test_deploy(self):
        from unittest.mock import patch
        t = remote.Tunnel()
        with patch.object(remote, "check_port"), patch.object(remote.shutil, "which", return_value="ssh"), \
                patch.object(remote.ssh_install,"install") as install, patch.object(t,"connect",return_value={"connected":True}):
            install.side_effect = remote.StudioError("failed")
            with self.assertRaises(remote.StudioError):
                t.deploy({"host":"gpu"}, ".")
            self.assertFalse(t.status()["stage"])
            install.side_effect = None
            install.return_value = "private"
            self.assertEqual(t.deploy({"host":"gpu"}, ".")["worker_token"], "private")
            self.assertNotIn("worker_token", t.status())

    def test_port_conflict(self):
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            sock.listen()
            with self.assertRaises(remote.StudioError):
                remote.check_port(sock.getsockname()[1])
