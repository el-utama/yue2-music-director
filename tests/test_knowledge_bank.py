import json
from pathlib import Path
import shutil
import tempfile
import unittest
from yue2_music_director import knowledge_bank as kb

ROOT = Path(__file__).resolve().parents[1] / "data" / "knowledge_bank"


class KnowledgeBankTest(unittest.TestCase):
    def test_real_bundled_data_and_offline_retrieval(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "bank.sqlite"
            stats = kb.build(ROOT, db)
            self.assertEqual(stats["unique_works"], 12)
            self.assertEqual(stats["languages"], {"de": 5, "en": 7})
            for kind in ("lyric_assets", "score_assets", "automatic_harmony_assets"):
                self.assertEqual(stats[kind], 12)
            hits = kb.retrieve(db, "Schubert", "composer")
            self.assertEqual(len(hits), 5)
            self.assertTrue(all(h["features"]["lyric_bearing_notes"] > 0 for h in hits))
            self.assertTrue(all(h["features"]["notated_melodic_intervals"] for h in hits))
            self.assertTrue(all(0 < h["features"]["lexical_type_token_ratio"] <= 1 for h in hits))
            self.assertTrue(kb.retrieve(db, "Schnee", "lyricist"))
            self.assertTrue(any(h["work"]["language"] == "en" for h in kb.retrieve(db, "home", "lyricist")))
            self.assertEqual(kb.retrieve(db, "zzzznonexistent", "lyricist"), [])
            self.assertNotIn("lyrics", hits[0])
            self.assertEqual(kb.build(ROOT, db), stats)

    def test_english_expansion_retrieves_real_assets_and_numeric_features(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "bank.sqlite"
            kb.build(ROOT, db)
            expected = {"haydn-hob-xxvia" + n for n in ("25", "26", "27", "28", "30", "34")}
            for role in ("lyricist", "composer"):
                hits = kb.retrieve(db, "Haydn", role, limit=20)
                self.assertEqual({h["work"]["work_id"] for h in hits}, expected)
                self.assertTrue(all(h["work"]["language"] == "en" for h in hits))
                for h in hits:
                    self.assertGreater(h["features"]["lyric_bearing_notes"], 0)
                    self.assertGreater(h["features"]["text_words"], 0)
                    self.assertGreater(h["features"]["auto_harmony_recognized_tokens"], 0)
                    self.assertNotIn("lyrics", h)
            self.assertTrue(any(h["work"]["work_id"] == "haydn-hob-xxvia25"
                                for h in kb.retrieve(db, "mermaid", "lyricist")))

    def test_rejected_manifest_preserves_existing_database(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            shutil.copytree(ROOT, root)
            db = Path(temp) / "bank.sqlite"
            kb.build(root, db)
            before = db.read_bytes()
            path = root / "manifest.json"
            original = json.loads(path.read_text(encoding="utf-8"))
            for mode in ("rights", "duplicate", "checksum"):
                manifest = json.loads(json.dumps(original))
                if mode == "rights":
                    manifest["works"][0]["rights"] = "unknown"
                elif mode == "duplicate":
                    manifest["works"].append(manifest["works"][0])
                else:
                    manifest["works"][0]["assets"]["lyrics"]["git_blob_sha"] = "0" * 40
                path.write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaises(ValueError):
                    kb.build(root, db)
                self.assertEqual(db.read_bytes(), before)
            with self.assertRaises(ValueError):
                kb.retrieve(db, "", "lyricist")

    def test_external_layout_and_missing_full_batch_preserves_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "manifest"
            shutil.copytree(ROOT, root)
            source = Path(temp) / "source checkout"
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            full = json.loads((root / "winterreise-full.json").read_text(encoding="utf-8"))
            self.assertEqual(len(full["works"]), 24)
            db = Path(temp) / "bank.sqlite"
            kb.build(root, db)
            before = db.read_bytes()
            for row in manifest["works"]:
                for item in row["assets"].values():
                    target = source / item["source_path"]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(root / item["file"], target)
            with self.assertRaises(ValueError):
                kb.build(root, db, external_root=source)
            self.assertEqual(db.read_bytes(), before)
            ids = {w["work_id"] for w in manifest["works"]}
            full["works"] = [w for w in full["works"] if w["work_id"] in ids]
            (root / "winterreise-full.json").write_text(json.dumps(full), encoding="utf-8")
            self.assertEqual(kb.build(root, db, external_root=source)["unique_works"], 12)
