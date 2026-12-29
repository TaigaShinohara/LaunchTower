import tempfile
import unittest
from pathlib import Path
import health_terms
import suggest
import update
import launchtower


class Signals(unittest.TestCase):
    def test_models_and_generated_formatting(self):
        source = "@collection\nclass Book {\n Id id = Isar.autoIncrement;\n @ignore\n String draft;\n String? title;\n}"
        fields = update.facts({"book.dart": source})["schema"]
        self.assertIn("Isar Book.title: String?", fields)
        self.assertFalse(any("draft" in row for row in fields))
        changed = update.facts({"book.dart": source.replace("String?", "int")})["schema"]
        self.assertEqual(changed - fields, {"Isar Book.title: int"})
        generated = "const BookSchema = CollectionSchema(name: r'Book', properties: {r'title': PropertySchema(id: 0, name: r'title', type: IsarType.string),});"
        one = update.facts({"book.g.dart": generated})["schema"]
        self.assertIn("Isar Book.title: string", one)
        self.assertEqual(one, update.facts({"book.g.dart": generated.replace(",", ",\n    ")})["schema"])
        self.assertIn("Room", update.facts({"a.kt": "import androidx.room.Entity"})["unsupported"])

    def test_dependency_is_a_question_and_tools_are_skipped(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            for name in (".toolchains", ".fvm", ".symlinks"):
                (base / name).mkdir()
                (base / name / "sample.dart").write_text("heart rate")
            self.assertEqual([], list(health_terms.files(base)))
            (base / "pubspec.yaml").write_text("  in_app_purchase: ^3")
            (base / "flags.dart").write_text("const b = bool.fromEnvironment('ENABLE_IAP', defaultValue: false);")
            self.assertNotIn("purchases", [row["key"] for row in suggest.suggestions(base)])
            item = suggest.purchase_check(base, ["--dart-define=ENABLE_IAP=true"])
            self.assertIn("ENABLE_IAP", str(item))
            self.assertIn("true", str(item))
            self.assertNotIn("value", item)

    def test_missing_mapping_is_named_and_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            target = dict(platform="ios", privacy_manifest_sources={"removed/PrivacyInfo.xcprivacy": "Plugin.bundle/p"})
            artifact = dict(state="pass", format=".ipa")
            launchtower.manifest_notes(root, target, artifact)
            self.assertIn("removed/PrivacyInfo.xcprivacy", artifact["message"])
            self.assertIn("Plugin.bundle/p", artifact["message"])
            self.assertTrue(target["privacy_manifest_sources"])
