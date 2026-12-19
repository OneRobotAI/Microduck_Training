import json
import os
import unittest
from unittest.mock import patch

from training_studio.cloud import endpoint
from training_studio.language import interpret
from training_studio.config import StudioError


class CloudTests(unittest.TestCase):
    @patch("training_studio.cloud.http.client.HTTPSConnection")
    def test_providers(self, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        content = json.dumps(dict(actions=["nod","bow"],duration=6,power=1,bpm=90))
        response.read.return_value = json.dumps({"choices":[{"message":{"content":content}}]}).encode()
        for provider, host, path in [
            ("gemini","generativelanguage.googleapis.com","/v1beta/openai/chat/completions"),
            ("qwen","ws-test.cn-beijing.maas.aliyuncs.com","/compatible-mode/v1/chat/completions"),
            ("openai","api.openai.com","/v1/chat/completions"),
            ("deepseek","api.deepseek.com","/chat/completions"),
        ]:
            params = dict(provider=provider, workspace="ws-test", api_key="test-key", url="https://invalid.invalid")
            result=interpret("test-model", "打招呼", settings=params)
            self.assertEqual(result["actions"],["nod","bow"])
            self.assertEqual(connect.call_args.args[0],host)
            args = connect.return_value.request.call_args
            self.assertEqual(args.args, ("POST",path))
            self.assertEqual(args.kwargs["headers"]["Authorization"],"Bearer test-key")
            self.assertNotIn(b"test-key",args.kwargs["body"])
            self.assertNotIn("test-key",str(result))

    def test_region_validation(self):
        self.assertEqual(endpoint("qwen",{"region":"ap-southeast-1"})[0],"dashscope-intl.aliyuncs.com")
        for invalid in ({"region":"unknown"},{"workspace":"x.y"},{"region":"us-east-1"}):
            with self.assertRaises(StudioError):
                endpoint("qwen",invalid)

    @patch.dict(os.environ,{"DASHSCOPE_API_KEY":"test-token"})
    @patch("training_studio.cloud.http.client.HTTPSConnection")
    def test_no_error_leak(self,connect):
        response=connect.return_value.getresponse.return_value
        response.status=401
        response.read.return_value=b"test-token"
        with self.assertRaises(StudioError) as ex:
            interpret("qwen-plus","点头",settings={"provider":"qwen"})
        self.assertNotIn("test-token",str(ex.exception))
        self.assertIn("401",str(ex.exception))
        response.read.assert_not_called()
