"""Offline SDK adapters for cloudflow.py. No SDK installation, real files or endpoints."""
import contextlib
import io
import json
import sys
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

SCRIPT = compile(Path(__file__).with_name("cloudflow.py").read_bytes(), "cloudflow.py", "exec")
SCOPE = "kqqa-llm-" + "a" * 16
PREFIX = "kernuq-qa/" + SCOPE + "/"
KEY = PREFIX + "asset/uploads/example.docx"
VAULT = "vault://data/storage/" + SCOPE
R2 = dict(provider="cloudflare_r2", region="auto", path_style=True, use_ssl=True,
          endpoint="https://" + "b" * 32 + ".r2.cloudflarestorage.com",
          bucket="offline", access_key_id="fixture-public-id", secret_access_key="fixture-private-value")
VIRTUAL = {
    "qns3": dict(R2, provider="qiniu", region="cn-south-1", path_style=False, endpoint="s3.cn-south-1.qiniucs.com"),
    "cos": dict(R2, provider="tencent_cos", region="ap-guangzhou", path_style=False, endpoint="cos.ap-guangzhou.myqcloud.com"),
}


class CloudflowAdapters(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.list_objects_v2.return_value = dict(IsTruncated=False, KeyCount=0)
        self.s3 = Mock(return_value=self.client)
        self.oss = Mock(return_value=self.client)

    def run_start(self, stores, port=None, node="kq-qa-cloudflow"):
        env = {} if port is None else {"KQ_CLOUDFLOW_PORT": port}
        base = "http://127.0.0.1:" + (port or "22772")

        def fake_request(req, timeout):
            self.assertEqual((req.full_url, req.get_header("Origin")), (base + "/rpc", base))
            params = json.loads(req.data)
            method = params["method"]
            if method == "console.catalog.save":
                self.assertEqual(params["params"]["spec"], dict(next(iter(stores.values())), key_prefix=PREFIX))
            response = {"cortex.runtime_profile": dict(node_id=node),
                        "console.infra.status": dict(can_manage=True, object_storages=[], asset_backend=dict(mode="local")),
                        "console.workspace.provider.list": dict(selected="provider://llm/local/qwen4-sim"),
                        "console.catalog.save": dict(uri=VAULT), "console.catalog.probe": dict(reachable=True),
                        "console.infra.asset_switch": dict(mode="cloud", storage_uri=VAULT)}
            result = io.BytesIO(json.dumps({"result": response[method]}).encode())
            result.status = 200
            return result

        files = {"stores.json": json.dumps(stores), "token": "offline-fixture", "scope": SCOPE}
        modules = {"boto3": SimpleNamespace(client=self.s3),
                   "botocore.config": SimpleNamespace(Config=lambda **kwargs: kwargs),
                   "oss2": SimpleNamespace(AuthV4=Mock(), Bucket=self.oss)}
        buf, state, local = io.StringIO(), {}, Mock()
        local.open.side_effect = fake_request
        with contextlib.ExitStack() as stack:
            for manager in (patch.dict(sys.modules, modules), patch.object(sys, "argv", ["cloudflow.py", "start"]),
                            patch.dict("os.environ", env, clear=True),
                            patch("os.umask"), patch("socket.socket.connect", side_effect=AssertionError("no network")),
                            patch.object(Path, "stat", return_value=SimpleNamespace(st_mode=0o600)),
                            patch.object(Path, "read_text", lambda path: files[path.name]),
                            patch.object(Path, "open", return_value=io.StringIO()),
                            patch.object(urllib.request, "build_opener", return_value=local), contextlib.redirect_stdout(buf)):
                stack.enter_context(manager)
            exec(SCRIPT, state)
        self.assertNotIn("fixture", buf.getvalue())
        rows = [json.loads(line) for line in buf.getvalue().splitlines()]
        self.assertTrue(all(row["ok"] for row in rows))
        self.assertEqual([row["case"] for row in rows], ["qwen4", *[next(iter(stores)) + "." + suffix
                         for suffix in ("empty.start", "register", "probe")], "switch.cloud"])
        return state

    def test_r2_reads_are_scoped_and_verified(self):
        api = self.run_start({"r2": R2})
        cfg = self.s3.call_args.kwargs
        self.assertEqual((cfg["endpoint_url"], cfg["region_name"], cfg["config"]["s3"]["addressing_style"]),
                         (R2["endpoint"], "auto", "path"))
        self.assertTrue(cfg["verify"] and cfg["use_ssl"])
        self.assertNotIn("request_checksum_calculation", cfg["config"])
        self.oss.assert_not_called()
        self.client.list_objects_v2.assert_called_once_with(Bucket="offline", Prefix=PREFIX, MaxKeys=40)
        self.client.head_object.return_value = dict(ContentLength=3, ETag="etag")
        stream = io.BytesIO(b"abc")
        self.client.get_object.return_value = dict(Body=stream, ContentLength=3, ETag="etag")
        self.assertEqual(api["cloud_bytes"](KEY), b"abc")
        self.client.get_object.assert_called_once_with(Bucket="offline", Key=KEY)
        self.assertTrue(stream.closed)
        self.assertTrue(api["object_exists"](KEY))
        self.client.get_object.return_value = dict(Body=io.BytesIO(b"xyz"), ContentLength=3, ETag="changed")
        with self.assertRaises(RuntimeError):
            api["cloud_bytes"](KEY)
        self.assertTrue(self.client.get_object.return_value["Body"].closed)
        for listing in (dict(IsTruncated=True), dict(IsTruncated=False, Contents=[dict(Key="foreign")])):
            self.client.list_objects_v2.return_value = listing
            with self.assertRaises(RuntimeError):
                api["keys"]()

    def test_only_missing_object_counts_as_absent(self):
        exists = self.run_start({"r2": R2})["object_exists"]
        for status, code in ((403, "AccessDenied"), (404, "NoSuchBucket"), (404, "404"), (404, "NoSuchKey")):
            exc = RuntimeError("provider-diagnostic")
            exc.response = dict(ResponseMetadata=dict(HTTPStatusCode=status), Error=dict(Code=code))
            self.client.head_object.side_effect = exc
            if code in ("404", "NoSuchKey"):
                self.assertFalse(exists(KEY))
            else:
                with self.assertRaisesRegex(RuntimeError, "^R2 existence check failed$"):
                    exists(KEY)

    def test_virtual_hosts_and_custom_loopback(self):
        for alias, spec in VIRTUAL.items():
            for endpoint in (spec["endpoint"], "https://" + spec["endpoint"] + "/"):
                with self.subTest(alias=alias, endpoint=endpoint):
                    self.client.reset_mock()
                    api = self.run_start({alias: dict(spec, endpoint=endpoint)}, port="24301")
                    self.assertEqual(api["base"], "http://127.0.0.1:24301")
                    self.assertIsNone(api["NoRedirect"]().redirect_request())
                    cfg = self.s3.call_args.kwargs
                    self.assertEqual((cfg["endpoint_url"], cfg["region_name"]),
                                     ("https://" + spec["endpoint"], spec["region"]))
                    self.assertTrue(cfg["verify"] and cfg["use_ssl"])
                    self.assertEqual(cfg["config"]["signature_version"], "s3v4")
                    self.assertEqual(cfg["config"]["s3"], {"addressing_style": "virtual"})
                    self.assertEqual(cfg["config"]["request_checksum_calculation"], "when_required")
                    self.client.list_objects_v2.assert_called_once_with(Bucket="offline", Prefix=PREFIX, MaxKeys=40)
                    self.client.head_object.return_value = dict(ContentLength=3, ETag="same")
                    self.client.get_object.return_value = dict(Body=io.BytesIO(b"abc"), ContentLength=3, ETag="same")
                    self.assertEqual(api["cloud_bytes"](KEY), b"abc")
                    self.assertTrue(api["object_exists"](KEY))
        self.oss.assert_not_called()

    def test_virtual_client_rejects_other_regions_hosts_or_settings(self):
        for alias, spec in VIRTUAL.items():
            for change in (dict(provider="s3"), dict(region="cn-other"), dict(path_style=True), dict(use_ssl=False),
                           dict(endpoint="http://" + spec["endpoint"]), dict(endpoint=spec["endpoint"] + ".invalid")):
                with self.subTest(alias=alias, change=change), self.assertRaises(AssertionError):
                    self.run_start({alias: dict(spec, **change)})
        self.s3.assert_not_called()

    def test_loopback_guard(self):
        for port in ("0", "-1", "65536", "1234/extra", "1@other", "127.0.0.1:80", ""):
            with self.subTest(port=port), self.assertRaises(AssertionError):
                self.run_start({"cos": VIRTUAL["cos"]}, port=port)
        self.s3.assert_not_called()
        with self.assertRaises(AssertionError):
            self.run_start({"cos": VIRTUAL["cos"]}, port="23081", node="foreign")
        self.client.list_objects_v2.assert_not_called()

    def test_invalid_configuration_stops_before_client(self):
        for update in (dict(region=""), dict(use_ssl=False), dict(path_style=False), dict(endpoint="http://example.invalid"),
                       dict(endpoint=R2["endpoint"] + "/bucket"), dict(endpoint=R2["endpoint"] + "?extra=1")):
            with self.assertRaises(AssertionError):
                self.run_start({"r2": dict(R2, **update)})
        with self.assertRaises(AssertionError):
            self.run_start({"r2": R2, "oss": {}})
        self.s3.assert_not_called()

    def test_oss_path_and_names_unchanged(self):
        self.client.list_objects_v2.return_value = SimpleNamespace(is_truncated=False, object_list=[])
        api = self.run_start({"oss": dict(R2, provider="aliyun_oss", region="cn-shenzhen",
                                          endpoint="oss-cn-shenzhen.aliyuncs.com")})
        self.s3.assert_not_called()
        self.client.list_objects_v2.assert_called_once_with(prefix=PREFIX, max_keys=40)
        self.client.get_object.return_value = io.BytesIO(b"oss")
        self.assertEqual(api["cloud_bytes"](KEY), b"oss")
        self.client.object_exists.return_value = False
        self.assertFalse(api["object_exists"](KEY))


if __name__ == "__main__":
    unittest.main()
