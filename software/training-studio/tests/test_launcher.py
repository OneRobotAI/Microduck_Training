import os
import unittest
from unittest.mock import patch

import run


class LauncherTests(unittest.TestCase):
    def test_reuse_cloud(self):
        with patch.dict(os.environ, {"STUDIO_ACCESS_TOKEN": ""}), \
             patch("sys.argv", ["run.py", "--demo", "--open-ssh"]), \
             patch.object(run, "existing_console", return_value="demo"), \
             patch.object(run, "open_studio") as browser, patch.object(run, "StudioService") as service:
            run.main()
            browser.assert_called_once_with("http://127.0.0.1:8093/#/remote")
            service.assert_not_called()

    def test_wsl_browser(self):
        with patch.dict(os.environ, {"WSL_DISTRO_NAME":"Ubuntu"}), \
             patch.object(run.shutil, "which", return_value="explorer.exe"), \
             patch.object(run.subprocess, "Popen") as start:
            run.open_studio("http://127.0.0.1:8094")
            start.assert_called_once_with(["explorer.exe", "http://127.0.0.1:8094"])

    def test_unavailable(self):
        with patch.object(run.http.client, "HTTPConnection") as connection:
            connection.return_value.request.side_effect = ConnectionRefusedError()
            self.assertIsNone(run.existing_console(8094))
            connection.return_value.request.side_effect = None
            connection.return_value.getresponse.return_value.status = 403
            with self.assertRaises(run.StudioError):
                run.existing_console(8094)
