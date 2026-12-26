"""Offline coverage for the Codex Aixio PowerPoint MCP helper. Never use live credits."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aixio-fallback/scripts"))
import codex_pptx as ppt


class DeckWorkflow(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private" / "job.json"
        self.deck = Path(folder.name) / "演示.pptx"
        self.files = [Path(folder.name) / name for name in ("cover.png", "02.jpg", "03.webp")]
        for source in self.files:
            source.write_bytes(source.name.encode())
        self.store = "https://data.aixio.app/storage/v1/object/"
        self.job = str(uuid4())
        self.sources = []
        self.paid = []
        self.balance = 500
        self.phase = "running"
        self.lost = False
        self.trace = io.StringIO()
        self.enterContext(redirect_stdout(self.trace))
        self.transfer = self.enterContext(patch.object(ppt, "transfer"))

    def call(self, tool, **args):
        if tool == "account_info":
            return {"result": {"credits": self.balance}}
        if tool == "asset_upload":
            i = str(len(self.sources))
            self.sources.append(self.store + "public/input-images/" + i)
            return {"result": {"upload_url": self.store + "upload/sign/input-images/" + i,
                               "upload": self.sources[-1]}}
        if tool == "images_to_pptx":
            self.assertEqual(args["images"], self.sources)
            if "confirm_credits" not in args:
                self.assertEqual(set(args), {"images"})
                return {"status": "needs_confirmation", "credits": len(self.sources) * 5,
                        "pages": len(self.sources), "started": False}
            self.paid.append(args)
            if self.lost:
                raise TimeoutError()
            return {"status": "accepted", "id": self.job}
        self.assertEqual((tool, args), ("pptx_status", {"id": self.job}))
        return {"status": self.phase, "output": {"pptx_url": self.store + "sign/layer-editor-files/file"}}

    def state(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def submit(self, n, replay=False):
        return ppt.submit(self.call, self.path, self.state(), n, replay)

    def test_one_ordered_batch_then_download(self):
        for count in (1, 3, 9, 20):
            with self.subTest(count=count):
                self.path = self.path.with_name(f"{count}.json")
                self.sources.clear()
                self.paid.clear()
                self.transfer.reset_mock()
                inputs = (self.files * 7)[:count]
                q = ppt.quote(self.call, self.path, inputs, "convert selected images")
                self.assertEqual(q["credits"], count * 5)
                self.assertEqual(q["balance"], self.balance)
                self.assertEqual(q["remaining"], self.balance - count * 5)
                self.assertTrue(q["can_afford"])
                self.assertFalse(q["started"])
                self.assertFalse(self.paid)
                self.assertEqual([c.args[1] for c in self.transfer.call_args_list], [p.read_bytes() for p in inputs])
                self.submit(q["credits"])
                self.assertNotIn("args", self.state())
                with self.assertRaises(ValueError):
                    self.submit(q["credits"])
                self.phase = "running"
                self.transfer.reset_mock()
                ppt.status(self.call, self.state(), self.deck)
                self.transfer.assert_not_called()
                self.phase = "succeeded"
                r = ppt.status(self.call, self.state(), self.deck)
                self.assertEqual(r["file"], str(self.deck.resolve()))
                self.transfer.assert_called_once_with(self.store + "sign/layer-editor-files/file", output=self.deck)
                self.assertEqual(len(self.paid), 1)
                self.assertNotIn("https://", self.trace.getvalue())

    def test_quote_compares_live_balance_with_whole_batch(self):
        for balance, remaining, shortfall in [(15.1, 0.1, 0), (15, 0, 0), (14.9, None, 0.1), (0, None, 15)]:
            with self.subTest(balance=balance):
                self.balance = balance
                self.sources.clear()
                self.path = self.path.with_name(f"{balance}.json")
                q = ppt.quote(self.call, self.path, self.files, "one deck")
                self.assertEqual(q, {"pages": 3, "balance": balance, "credits": 15, "remaining": remaining,
                                     "can_afford": shortfall == 0, "shortfall": shortfall, "started": False})
                self.assertFalse(self.paid)
                self.assertNotIn("balance", self.state())

    def test_unknown_balance_is_not_a_shortfall(self):
        for balance in (None, True, "unknown", float("nan"), float("inf")):
            with self.subTest(balance=balance):
                self.balance = balance
                with self.assertRaisesRegex(ValueError, "Balance unavailable.*15 credits"):
                    ppt.credit_summary(self.call, 15)
        self.assertFalse(self.paid)

    def test_guard_quote_and_amount(self):
        for images in ([], self.files * 7):
            with self.assertRaises(ValueError):
                ppt.quote(self.call, self.path, images, "one deck")
        self.transfer.assert_not_called()
        ppt.quote(self.call, self.path, self.files, "one deck")
        with self.assertRaises(ValueError):
            self.submit(10)
        with self.assertRaises(ValueError):
            self.submit(15, replay=True)
        self.balance = 0
        with self.assertRaisesRegex(ValueError, "Balance 0, required 15, shortfall 15"):
            self.submit(15)
        self.balance = 100
        state = self.state()
        state["args"]["images"].reverse()
        with self.assertRaises(ValueError):
            ppt.submit(self.call, self.path, state, 15, False)
        self.assertFalse(self.paid)

    def test_lost_response_replays_exact_key_and_order(self):
        ppt.quote(self.call, self.path, self.files, "one deck")
        self.lost = True
        with self.assertRaises(TimeoutError):
            self.submit(15)
        with self.assertRaises(ValueError):
            self.submit(15)
        self.lost = False
        self.balance = 0
        self.submit(15, replay=True)
        self.assertEqual(self.paid[0], self.paid[1])
        self.transfer.reset_mock()
        for phase in ("cancelled", "failed"):
            self.phase = phase
            self.assertEqual(ppt.status(self.call, self.state(), self.deck)["status"], phase)
            with self.assertRaises(ValueError):
                self.submit(15, replay=True)
        self.transfer.assert_not_called()
        self.assertEqual(len(self.paid), 2)


class DeckDelivery(unittest.TestCase):
    def test_storage_guard_and_original_bytes(self):
        with self.assertRaises(ValueError):
            ppt.storage("https://example.org/storage/v1/object/public/input-images/file", "public/input-images/")
        raw = b"opaque server output"
        with TemporaryDirectory() as folder, patch.object(ppt, "build_opener") as opener:
            output = Path(folder) / "deck.pptx"
            url = "https://data.aixio.app/storage/v1/object/sign/layer-editor-files/deck"
            opener.return_value.open.return_value = io.BytesIO(raw)
            ppt.transfer(url, output=output)
            self.assertEqual(output.read_bytes(), raw)
            opener.return_value.open.return_value = io.BytesIO(b"another file")
            with self.assertRaises(ValueError):
                ppt.transfer(url, output=output)
            self.assertEqual(output.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
