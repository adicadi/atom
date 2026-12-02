"""Unit tests for part_geometry.part_from_dxf (stdlib unittest, no network)."""

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from part_geometry import part_from_dxf  # noqa: E402


def _dxf(entities: str) -> str:
    return "0\nSECTION\n2\nENTITIES\n" + entities + "0\nENDSEC\n0\nEOF\n"


def _poly(layer: str, pts: list[tuple[float, float, float]], closed: bool = True) -> str:
    out = f"0\nLWPOLYLINE\n8\n{layer}\n90\n{len(pts)}\n70\n{1 if closed else 0}\n"
    for x, y, b in pts:
        out += f"10\n{x}\n20\n{y}\n" + (f"42\n{b}\n" if b else "")
    return out


class PartFromDxfTest(unittest.TestCase):
    def _load(self, body: str, thickness: float = 3.0) -> dict:
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "plate.dxf"
            f.write_text(_dxf(body))
            return part_from_dxf(f, thickness)

    def test_plate_with_slot_and_hole_volume(self) -> None:
        body = (
            _poly("Outline", [(0, 0, 0), (100, 0, 0), (100, 50, 0), (0, 50, 0)])
            + _poly("Outline", [(10, 10, 0), (30, 10, 0), (30, 20, 0), (10, 20, 0)])
            + "0\nCIRCLE\n8\nHoles\n10\n60\n20\n25\n40\n5\n"
        )
        part = self._load(body)
        self.assertEqual(len(part["cutouts"]), 1)
        self.assertEqual(len(part["holes"]), 1)
        self.assertEqual(part["bbox_mm"], [0.0, 0.0, 100.0, 50.0])
        expected = (5000 - 200 - math.pi * 25) * 3
        self.assertAlmostEqual(part["volume_mm3"], expected, delta=0.1)

    def test_rounded_corner_arc_stays_inside_the_square(self) -> None:
        r = 8.0
        b = math.tan(math.pi / 8)
        pts = [(0, r, b), (r, 0, 0), (100 - r, 0, b), (100, r, 0), (100, 50 - r, b), (100 - r, 50, 0), (r, 50, b), (0, 50 - r, 0)]
        part = self._load(_poly("Outline", pts))
        self.assertEqual(part["bbox_mm"], [0.0, 0.0, 100.0, 50.0])
        exact = 5000 - 4 * (r * r - math.pi * r * r / 4)
        self.assertAlmostEqual(part["volume_mm3"], exact * 3, delta=exact * 3 * 0.002)
        for x, y in part["outline"]:
            self.assertTrue(0.0 <= x <= 100.0 and 0.0 <= y <= 50.0)

    def test_missing_outline_raises(self) -> None:
        with self.assertRaises(ValueError):
            self._load("0\nCIRCLE\n8\nHoles\n10\n1\n20\n1\n40\n1\n")


class RefreshPlatePartTest(unittest.TestCase):
    def test_refresh_follows_dxf_edits_and_keeps_part_on_bad_file(self) -> None:
        import os

        import pipeline

        square = _poly("Outline", [(0, 0, 0), (100, 0, 0), (100, 50, 0), (0, 50, 0)])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "plate.dxf"
            f.write_text(_dxf(square))
            part = part_from_dxf(f, 3.0)
            passport = {"stages": {"cad": {"data": {
                "part_type": "plate", "dxf_path": str(f), "dxf_mtime": f.stat().st_mtime_ns, "part": part, "bom": [],
            }}}}
            saved: list[int] = []
            original = pipeline.save_passport
            pipeline.save_passport = lambda _p: saved.append(1)  # type: ignore[assignment]
            try:
                self.assertIsNone(pipeline.refresh_plate_part(passport))
                f.write_text(_dxf(square + "0\nCIRCLE\n8\nHoles\n10\n50\n20\n25\n40\n5\n"))
                os.utime(f, ns=(1, f.stat().st_mtime_ns + 5_000_000))
                self.assertIn("refreshed", pipeline.refresh_plate_part(passport) or "")
                self.assertEqual(len(passport["stages"]["cad"]["data"]["part"]["holes"]), 1)
                f.write_text(_dxf(""))
                os.utime(f, ns=(1, f.stat().st_mtime_ns + 5_000_000))
                self.assertIn("could not be read", pipeline.refresh_plate_part(passport) or "")
                self.assertEqual(len(passport["stages"]["cad"]["data"]["part"]["holes"]), 1)
                self.assertIsNone(pipeline.refresh_plate_part(passport))
            finally:
                pipeline.save_passport = original  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main()
