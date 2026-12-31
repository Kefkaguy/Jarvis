"""Small local fixtures exercise model discovery and switching without starting inference."""
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import conversation
import localai


def gguf(path, kind=b"llama"):
    def field(data):
        return struct.pack("<Q", len(data)) + data

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sIQQ", b"GGUF", 3, 0, 2)
                     + field(b"general.architecture") + struct.pack("<I", 8) + field(kind)
                     + field(kind + b".block_count") + struct.pack("<II", 4, 12))
    return path


class LocalModels(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root, self.data = root, root / "data"
        self.data.mkdir()
        self.enterContext(patch.multiple(localai, HOME=self.data, CHOICE=self.data / "model.json",
                                         FOLDERS=self.data / "folders.json", _seen=(0, []), _drive_files=[]))
        self.enterContext(patch.dict(os.environ, OLLAMA_MODELS=str(root / "store")))
        self.enterContext(patch.object(localai, "memory", return_value=(12000, 8000)))
        self.enterContext(patch.object(localai, "places", lambda: [(self.data, "Jarvis")] +
                                       [(p, "Added folder") for p in localai.extra_folders()]))
        self.enterContext(patch.object(conversation, "HOME", self.data))

    def test_custom_folder_shards_filters_and_cancel(self):
        folder = self.root / "extra"
        a = gguf(folder / "tiny-00001-of-00002.gguf")
        b = gguf(folder / "tiny-00002-of-00002.gguf")
        gguf(folder / "tiny-mmproj.gguf")
        gguf(folder / "incomplete-00001-of-00002.gguf")
        gguf(folder / localai.POINTER)
        (folder / "invalid.gguf").write_bytes(b"GGUF")
        self.assertEqual(localai.scan(), [])
        self.assertEqual(localai.add_folder(folder), localai.add_folder(folder))
        rows = localai.scan()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["size"], a.stat().st_size + b.stat().st_size)
        self.assertEqual(rows[0]["layers"], 12)
        self.assertEqual(localai.extra_folders(), [folder])
        cancel = threading.Event()
        cancel.set()
        self.assertEqual(list(localai.candidates(folder, cancel=cancel)), [])

    def test_ollama_manifest_and_transformers(self):
        store = self.root / "store"
        gguf(store / "blobs" / ("sha256-" + "a" * 64))
        note = store / "manifests" / "mini" / "latest"
        note.parent.mkdir(parents=True)
        note.write_text(json.dumps(dict(layers=[dict(mediaType="application/vnd.ollama.image.model",
                                                    digest="sha256:" + "a" * 64)])))
        (self.data / "config.json").write_text('{"architectures":["LlamaForCausalLM"]}')
        (self.data / "model.safetensors").touch()
        ollama, hf = localai.scan()
        self.assertEqual(ollama["name"], "mini:latest")
        self.assertFalse(hf["fits"])
        with self.assertRaisesRegex(ValueError, "GGUF required"):
            localai.use(hf["path"])

    def test_off_persists_and_blocks_foreground_and_idle_boot(self):
        gguf(self.data / localai.MODEL)
        with patch.object(conversation, "stop_server") as stop:
            localai.turn_off()
            stop.assert_not_called()
        self.assertFalse(localai.enabled())
        self.assertEqual(localai.current()["path"], str(self.data / localai.MODEL))
        with self.assertRaisesRegex(ValueError, "Chat is off"):
            conversation.boot()
        with patch.object(conversation, "boot") as boot:
            conversation.idle_split()
            boot.assert_not_called()

    def test_switch_and_rollback(self):
        self.assertFalse(localai.enabled())
        first = str(gguf(self.data / "first.gguf"))
        second = str(gguf(self.data / "second.gguf"))
        localai.turn_off()
        reply = Mock()
        reply.json.return_value = dict(choices=[dict(message=dict(content='{"status":"ready"}'))])
        with patch.object(conversation.local, "post", return_value=reply), \
                patch.object(conversation, "boot", return_value={}) as boot, \
                patch.object(conversation, "shut"):
            self.assertEqual(localai.use(first), "first")
            self.assertTrue(localai.enabled())
            self.assertEqual(localai.current()["path"], first)
            with patch.object(conversation, "placement", side_effect=[{"pid": 12}, {}]):
                boot.side_effect = [RuntimeError("could not load"), {}]
                with self.assertRaisesRegex(ValueError, "Restored"):
                    localai.use(second)
                self.assertEqual(boot.call_count, 3)
                self.assertEqual(localai.current()["path"], first)
            localai.turn_off()
            boot.side_effect = None
            reply.json.return_value = {"choices": []}
            with self.assertRaisesRegex(ValueError, "Restored"):
                localai.use(second)
            self.assertFalse(localai.enabled())

    def test_cpu_only_and_memory_limits(self):
        self.assertIn("CPU", localai.verdict(2**30, 0, 9000)[1])
        self.assertFalse(localai.verdict(20 * 2**30, 0, 9000)[0])
        with patch.object(conversation, "free_vram", return_value=None):
            self.assertEqual(conversation.layers_that_fit(dict(layers=32, size=2**30)), 0)

    def test_unsupported_models_cannot_interrupt_chat(self):
        name = str(gguf(self.data / "embed.gguf", b"bert"))
        with patch.object(conversation, "shut") as shut:
            with self.assertRaisesRegex(ValueError, "Not a chat model"):
                localai.use(name)
            with self.assertRaisesRegex(ValueError, "missing"):
                localai.use(str(self.data / "missing.gguf"))
            shut.assert_not_called()

    def test_switch_cannot_claim_a_server_that_did_not_stop(self):
        path = str(gguf(self.data / "new.gguf"))
        with patch.object(conversation, "placement", return_value={"pid": 12}), \
                patch.object(conversation, "shut"), patch.object(conversation, "boot") as boot:
            with self.assertRaisesRegex(ValueError, "still running"):
                localai.use(path)
            boot.assert_not_called()
            self.assertEqual(localai.settings(), {})


if __name__ == "__main__":
    unittest.main()
