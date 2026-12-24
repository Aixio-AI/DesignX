"""Exercise the Aixio layer route offline, including lost replies and PPTX recovery."""
from importlib.util import find_spec
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


SCRIPTS = Path(__file__).resolve().parents[1] / "aixio-fallback/scripts"
sys.path.insert(0, str(SCRIPTS))
import layer_job as jobs
from pack_layers import package


JOB = "f01432c9-4bd3-4ef5-b49f-d543bf7af65e"
TOKEN = "offline-key-must-remain-private"
SOURCE = "https://store.supabase.co/owned/image.png"
SIGNED = "https://store.supabase.co/signed/upload?token=private"
RESULT = "https://store.supabase.co/signed/background?token=private"


def page():
    return {"width": 120, "height": 90, "decomposition": {"total_layer_count": 2},
            "layers": [
                {"kind": "image", "position": {"left": 0, "top": 0, "width": 120, "height": 90},
                 "z_index": 0, "url": RESULT},
                {"kind": "text", "position": {"left": 5, "top": 5, "width": 84, "height": 20},
                 "z_index": 1, "text": "Layer 1", "text_unit_px": 14}]}


@unittest.skipUnless(find_spec("PIL") and find_spec("pptx"), "Requires Pillow and python-pptx")
class LayerJobTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image
        temp = TemporaryDirectory(prefix="DesignX 图层 ")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.image = root / "source.png"
        self.state = root / "receipt.json"
        self.output = root / "out.pptx"
        Image.new("RGB", (120, 90), "white").save(self.image)
        self.enterContext(patch.dict(os.environ, AIXIO_API_KEY=TOKEN))
        self.calls = []
        self.post_timeout = False
        self.job = {"id": JOB, "status": "running"}
        self.open = self.enterContext(patch.object(jobs, "build_opener")).return_value.open
        self.open.side_effect = self.respond

    def respond(self, request, timeout):
        url = request.full_url
        self.calls.append((request.get_method(), url, request.data, request.get_header("Idempotency-key")))
        if url in (SIGNED, RESULT):
            self.assertIsNone(request.get_header("Authorization"))
            if url == SIGNED:
                self.assertEqual(request.get_method(), "PUT")
                self.assertEqual(request.get_header("Content-type"), "image/png")
                self.assertEqual(request.data, self.image.read_bytes())
                return BytesIO()
            return BytesIO(self.image.read_bytes())
        self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN)
        self.assertTrue(url.startswith(jobs.API))
        path = url[len(jobs.API):]
        if path == "/models":
            data = {"data": [{"id": jobs.MODEL, "kind": "image", "pricing": {}}]}
        elif path == "/uploads":
            data = {"upload_url": SIGNED, "source_url": SOURCE}
        elif path == "/generations":
            body = json.loads(request.data)
            self.assertEqual(body["params"], {"image_url": SOURCE, "output_width": 120, "output_height": 90})
            self.assertEqual(body, jobs.read_state(self.state)["input"])
            if self.post_timeout:
                raise TimeoutError("sensitive URL")
            data = {"id": JOB, "status": "accepted", "poll_after_seconds": 4, "replayed": False}
        elif path == "/generations/" + JOB:
            self.assertEqual(request.get_method(), "GET")
            data = self.job
        else:
            self.fail("Unexpected REST operation")
        return BytesIO(json.dumps(data).encode())

    def test_approval_and_existing_receipt(self):
        for action, inputs in [("start", [self.image, self.state]), ("replay", [self.state])]:
            result = subprocess.run([sys.executable, "-B", SCRIPTS / "layer_job.py", action, *inputs],
                                    capture_output=True, timeout=10, env={**os.environ, "AIXIO_API_KEY": ""})
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--approved", result.stderr)
        receipt = jobs.start(self.image, self.state)
        self.assertEqual(receipt["status"], "accepted")
        saved = self.state.read_text()
        for secret in (TOKEN, SIGNED, RESULT):
            self.assertNotIn(secret, saved + json.dumps(receipt))
        self.calls.clear()
        with self.assertRaises(ValueError):
            jobs.start(self.image, self.state)
        with self.assertRaises(ValueError):
            jobs.submit(self.state)
        self.assertFalse(self.calls)
        self.assertEqual(jobs.status(self.state)["poll_after_seconds"], 4)
        self.assertEqual(len(self.calls), 1)

    def test_loss_replays_only_identical_post(self):
        self.post_timeout = True
        with self.assertRaisesRegex(ValueError, "interrupted"):
            jobs.start(self.image, self.state)
        self.assertEqual(jobs.read_state(self.state)["status"], "submitting")
        self.post_timeout = False
        first = self.calls[-1]
        self.calls.clear()
        jobs.submit(self.state)
        self.assertEqual(self.calls, [first])
        self.assertTrue(first[3])

    def test_change_to_interrupted_input_stops_replay(self):
        self.post_timeout = True
        with self.assertRaises(ValueError):
            jobs.start(self.image, self.state)
        state = jobs.read_state(self.state)
        state["input"]["params"]["output_width"] += 1
        jobs.save(self.state, state)
        self.calls.clear()
        with self.assertRaisesRegex(ValueError, "changed"):
            jobs.submit(self.state)
        self.assertFalse(self.calls)

    def test_rejected_generation_cannot_be_replayed(self):
        def reject(request, timeout):
            if request.full_url == jobs.API + "/generations":
                raise HTTPError(request.full_url, 409, "conflict", {}, BytesIO())
            return self.respond(request, timeout)
        self.open.side_effect = reject
        with self.assertRaisesRegex(ValueError, "409"):
            jobs.start(self.image, self.state)
        self.assertEqual(jobs.read_state(self.state)["status"], "rejected")
        self.open.reset_mock()
        with self.assertRaisesRegex(ValueError, "rejected"):
            jobs.submit(self.state)
        self.open.assert_not_called()

    def test_failed_and_cancelled_do_not_resubmit(self):
        jobs.start(self.image, self.state)
        self.calls.clear()
        for phase in ("failed", "cancelled"):
            self.job.update(status=phase, error={"code": "internal", "retryable": True})
            self.assertEqual(jobs.status(self.state), {"id": JOB, "status": phase, "error_code": "internal"})
            with self.assertRaises(ValueError):
                jobs.submit(self.state)
            with self.assertRaises(ValueError):
                jobs.status(self.state, get_output=True)
        self.assertTrue(all(call[0] == "GET" for call in self.calls))

    def test_reject_mismatch_and_incomplete_success(self):
        jobs.start(self.image, self.state)
        self.job.update(status="succeeded", id="wrong", output=page())
        with self.assertRaises(ValueError):
            jobs.status(self.state)
        self.job.update(id=JOB)
        for output in ({}, {"layers": [{}]}, {**page(), "decomposition": {"fallback": True}},
                       {**page(), "decomposition": {"total_layer_count": 3}}):
            self.job["output"] = output
            with self.assertRaises(ValueError):
                jobs.status(self.state, get_output=True)
        self.assertFalse(any(c[1] == RESULT for c in self.calls))

    def test_incomplete_layers_fail_before_download(self):
        jobs.start(self.image, self.state)
        for layer, field in [(0, "url"), (1, "text"), (1, "position")]:
            output = page()
            del output["layers"][layer][field]
            self.job.update(status="succeeded", output=output)
            with self.assertRaises(ValueError):
                jobs.status(self.state, get_output=True)
            self.assertFalse(jobs.read_state(self.state)["layers_valid"])
        self.assertFalse(any(c[1] == RESULT for c in self.calls))

    def test_invalid_api_key_is_never_echoed(self):
        with patch.dict(os.environ, AIXIO_API_KEY=TOKEN + "\ninvalid"):
            with self.assertRaises(ValueError) as error:
                jobs.check()
            self.assertNotIn(TOKEN, str(error.exception))
            self.open.assert_not_called()

    def test_storage_and_errors(self):
        for url in ("http://data.aixio.app/path", "https://bad.invalid/", "https://user@x.supabase.co/"):
            with self.assertRaises(ValueError):
                jobs.storage(url)
        self.open.assert_not_called()
        self.open.side_effect = HTTPError(SIGNED, 503, TOKEN, {"Retry-After": "15"}, BytesIO())
        with self.assertRaisesRegex(ValueError, "503.*15") as ctx:
            jobs.storage(SIGNED)
        self.assertNotIn(SIGNED, str(ctx.exception))
        self.assertNotIn(TOKEN, str(ctx.exception))
        self.assertIsNone(jobs.NoRedirect().redirect_request(None, None, None, None, None, None))

    def test_pack_existing_job_rechecks_without_post(self):
        jobs.start(self.image, self.state)
        self.job.update(status="succeeded", output=page())
        self.calls.clear()
        report = package([self.state], self.output, rest=True)
        self.assertEqual(report["slides"], [{"objects": 2, "pictures": 1, "text_boxes": 1}])
        self.assertEqual([c[:2] for c in self.calls],
                         [("GET", jobs.API + "/generations/" + JOB), ("GET", RESULT)])
        self.assertNotIn(RESULT, self.state.read_text())
        with self.assertRaises(ValueError):
            package([self.state], self.output, rest=True)
        self.assertEqual(len(self.calls), 2)

    def test_pack_local_mcp_in_order_without_network(self):
        from pptx import Presentation
        source = page()
        source["layers"][0]["path"] = self.image.name
        second = self.state.with_name("second.json")
        self.state.write_text(json.dumps(source))
        source["layers"][1]["text"] = "Layer 2"
        second.write_text(json.dumps(source))
        self.assertEqual(package([second, self.state], self.output)["pages"], 2)
        deck = Presentation(self.output)
        self.assertEqual([s.shapes[1].text for s in deck.slides], ["Layer 2", "Layer 1"])
        self.open.assert_not_called()

    def test_bad_local_asset_or_job_never_publishes(self):
        self.state.write_text(json.dumps(dict(page(), state="done", status="failed")))
        with self.assertRaises(ValueError):
            package([self.state], self.output)
        for phase, filename in (("failed", self.image.name), ("done", "../outside.png"),
                                ("done", str(self.image)), ("done", "missing.png")):
            source = dict(page(), state=phase)
            source["layers"][0]["path"] = filename
            self.state.write_text(json.dumps(source))
            with self.assertRaises((ValueError, OSError)):
                package([self.state], self.output)
            self.assertFalse(self.output.exists())
        self.open.assert_not_called()


if __name__ == "__main__":
    unittest.main()
