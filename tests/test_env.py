import importlib
from pathlib import Path
import re
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent


class TestEnvironmentSetup(unittest.TestCase):
    """T-001 開発環境定義と基本ディレクトリ構成のテスト（NFR-001 / D-21）。"""

    def test_nfr_001_required_project_structure_exists(self) -> None:
        """NFR-001: T-001 で規定された基本ファイル・ディレクトリが存在することを確認する。"""
        expected_paths = [
            ROOT_DIR / "requirements.txt",
            ROOT_DIR / "src" / "__init__.py",
            ROOT_DIR / "tests" / "__init__.py",
            ROOT_DIR / "assets" / "images" / ".gitkeep",
            ROOT_DIR / "data" / "test_images" / ".gitkeep",
        ]
        for path in expected_paths:
            with self.subTest(path=str(path.relative_to(ROOT_DIR))):
                self.assertTrue(path.is_file(), f"必要なファイルが見つかりません: {path}")

    def test_nfr_001_requirements_txt_pins_allowed_libraries(self) -> None:
        """NFR-001 / D-21: requirements.txt に許可された4ライブラリのバージョンが固定されていることを確認する。"""
        req_path = ROOT_DIR / "requirements.txt"
        self.assertTrue(req_path.is_file(), "requirements.txt が存在しません。")

        lines = [
            line.strip()
            for line in req_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        expected_packages = {"opencv-python", "mediapipe", "numpy", "PyQt5"}
        found_packages: set[str] = set()

        pin_pattern = re.compile(r"^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.-]+)$")
        for line in lines:
            match = pin_pattern.match(line)
            self.assertIsNotNone(
                match,
                f"バージョン固定（package==version）形式ではありません: {line}",
            )
            pkg_name = match.group(1)
            self.assertIn(
                pkg_name,
                expected_packages,
                f"AGENTS.md で許可されていないライブラリが含まれています: {pkg_name}",
            )
            found_packages.add(pkg_name)

        self.assertEqual(found_packages, expected_packages)

    def test_nfr_001_import_required_libraries(self) -> None:
        """NFR-001: 4つの必須ライブラリ（cv2, mediapipe, numpy, PyQt5）が import できることを確認する。"""
        modules = [
            "cv2",
            "mediapipe",
            "numpy",
            "PyQt5",
            "PyQt5.QtCore",
            "PyQt5.QtGui",
            "PyQt5.QtWidgets",
        ]
        for mod_name in modules:
            with self.subTest(module=mod_name):
                mod = importlib.import_module(mod_name)
                self.assertIsNotNone(mod)


if __name__ == "__main__":
    unittest.main()
