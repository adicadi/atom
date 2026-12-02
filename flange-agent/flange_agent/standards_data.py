"""Curated public-table values with sources (verified 2026-12-02 against the pages listed in SRC).

Notes from verification:
- EN 1092-1:2018 Fig. 4 NOTE 1: "Dimension C includes the raised face thickness." -> spec.thickness_mm is
  overall and strength is checked on C - f1.
- f1 bands (2 mm DN10-32, 3 mm DN40-250, 4 mm DN300-500) read from 2018 Table 8: medium confidence
  (the 2002 edition used f1 = 2 for all sizes).
- PN10/PN16 DN65: 8 holes (2018); 4 allowed by agreement for steel flanges.
- ISO 273 M12-M16: public sources disagree; DIN/ISO-based series (precifast, de.wikipedia) used.
- Gasket m/y: ASME VIII-1 Table 2-5.1 as reproduced publicly; compressed non-asbestos fibre uses the legacy
  "asbestos with suitable binder" rows as proxy; PTFE has no row -> 1/8 in sheet proxy, low confidence.
"""
from .standards import ASME_B165, EN1092, EN1514_IBC, GASKET_FACTORS, INCH_BOLTS, ISO273, METRIC_BOLTS, SRC

SRC["en1092"] = [
    "https://www.savoypipinginc.com/material-data-sheet/en-1092-1-pn-16-dimension-weight-flanges.pdf",
    "https://womicsteel.com/uploads/EN1092-1-2018_Flanges-and-their-joints-Circular-flanges-for-pipes-valvesfittings-and-accessories-PN-designated-Part-1-Steel-flanges.pdf",
    "https://blog.projectmaterials.com/flanges/flange-dimensions/en-1092-blind-flange-sizes",
    "https://roymech.org/Useful_Tables/Flanges/BSEN1092_16_Dimensions.html",
]
SRC["en1514"] = ["https://kr.gore.com/sites/default/files/2025-04/gore-gasket-dimensions-en15514-en-2025.pdf"]
SRC["iso273"] = ["https://www.precifast.de/tabelle-metrisches-gewinde-din-iso/", "https://de.wikipedia.org/wiki/Durchgangsbohrung"]
SRC["iso898"] = ["https://www.engineeringtoolbox.com/metric-bolts-minimum-ultimate-tensile-proof-loads-d_2026.html", "https://www.trfastenings.com/knowledge-base/metric-screws/screws-and-bolts-mechanical-properties"]
SRC["gasket_factors"] = ["https://whatispiping.com/gasket-m-and-y-factors/", "https://www.pumpsandsystems.com/what-are-m-and-y-gasket-design-constants-and-how-are-they-used"]
SRC["asme_b165"] = [
    "https://texasflange.com/products/flange-dims-weights/ansi-b16-5-forged-flanges/class-150/",
    "https://texasflange.com/products/flange-dims-weights/ansi-b16-5-forged-flanges/class-300/",
    "https://apiint.com/wp-content/uploads/2026/04/Attachment-2.B-ENG2-B16.5-Flange-Nominal-Dimensions-Rev.A.pdf",
]

# ----------------------------------------------------------------- EN 1092-1:2018 Type 05: D/K/L/n/bolt/C
_TYPE05 = {
    10: {15: (95, 65, 14, 4, "M12", 16), 20: (105, 75, 14, 4, "M12", 18), 25: (115, 85, 14, 4, "M12", 18), 32: (140, 100, 18, 4, "M16", 18),
         40: (150, 110, 18, 4, "M16", 18), 50: (165, 125, 18, 4, "M16", 18), 65: (185, 145, 18, 8, "M16", 18), 80: (200, 160, 18, 8, "M16", 20),
         100: (220, 180, 18, 8, "M16", 20), 125: (250, 210, 18, 8, "M16", 22), 150: (285, 240, 22, 8, "M20", 22), 200: (340, 295, 22, 8, "M20", 24),
         250: (395, 350, 22, 12, "M20", 26), 300: (445, 400, 22, 12, "M20", 26), 350: (505, 460, 22, 16, "M20", 26), 400: (565, 515, 26, 16, "M24", 26)},
    25: {15: (95, 65, 14, 4, "M12", 16), 20: (105, 75, 14, 4, "M12", 18), 25: (115, 85, 14, 4, "M12", 18), 32: (140, 100, 18, 4, "M16", 18),
         40: (150, 110, 18, 4, "M16", 18), 50: (165, 125, 18, 4, "M16", 20), 65: (185, 145, 18, 8, "M16", 22), 80: (200, 160, 18, 8, "M16", 24),
         100: (235, 190, 22, 8, "M20", 24), 125: (270, 220, 26, 8, "M24", 26), 150: (300, 250, 26, 8, "M24", 28), 200: (360, 310, 26, 12, "M24", 30),
         250: (425, 370, 30, 12, "M27", 32), 300: (485, 430, 30, 16, "M27", 34), 350: (555, 490, 33, 16, "M30", 38), 400: (620, 550, 36, 16, "M33", 40)},
}
_TYPE05[16] = {dn: v for dn, v in _TYPE05[10].items() if dn <= 150} | {
    200: (340, 295, 22, 12, "M20", 24), 250: (405, 355, 26, 12, "M24", 26), 300: (460, 410, 26, 12, "M24", 28),
    350: (520, 470, 26, 16, "M24", 30), 400: (580, 525, 30, 16, "M27", 32)}
_TYPE05[40] = {dn: v for dn, v in _TYPE05[25].items() if dn <= 150} | {
    200: (375, 320, 30, 12, "M27", 36), 250: (450, 385, 33, 12, "M30", 38), 300: (515, 450, 33, 16, "M30", 42),
    350: (580, 510, 36, 16, "M33", 46), 400: (660, 585, 39, 16, "M36", 50)}

# raised face d1 by DN -> (PN10, PN16, PN25, PN40)
_D1 = {15: (45,) * 4, 20: (58,) * 4, 25: (68,) * 4, 32: (78,) * 4, 40: (88,) * 4, 50: (102,) * 4, 65: (122,) * 4, 80: (138,) * 4,
       100: (158, 158, 162, 162), 125: (188,) * 4, 150: (212, 212, 218, 218), 200: (268, 268, 278, 285), 250: (320, 320, 335, 345),
       300: (370, 378, 395, 410), 350: (430, 438, 450, 465), 400: (482, 490, 505, 535)}
_PN_IDX = {10: 0, 16: 1, 25: 2, 40: 3}


def _f1(dn: int) -> int:
    return 2 if dn <= 32 else 3 if dn <= 250 else 4


for _pn, _rows in _TYPE05.items():
    for _dn, (D, K, L, n, b, C) in _rows.items():
        EN1092[(_dn, _pn)] = {"D": D, "K": K, "L": L, "n": n, "bolt": b, "C": C, "d1": _D1[_dn][_PN_IDX[_pn]], "f1": _f1(_dn), "confidence": "high", "f1_confidence": "medium"}

# ----------------------------------------------------------------- EN 1514-1 IBC: inner, outer (PN10/16/25/40)
_IBC = {15: (22, (51,) * 4), 20: (27, (61,) * 4), 25: (34, (71,) * 4), 32: (43, (82,) * 4), 40: (49, (92,) * 4), 50: (61, (107,) * 4),
        65: (77, (127,) * 4), 80: (89, (142,) * 4), 100: (115, (162, 162, 168, 168)), 125: (141, (192, 192, 194, 194)),
        150: (169, (218, 218, 224, 224)), 200: (220, (273, 273, 284, 290)), 250: (273, (328, 329, 340, 352)),
        300: (324, (378, 384, 400, 417)), 350: (356, (438, 444, 457, 474)), 400: (407, (489, 495, 514, 546))}
for _dn, (_id, _ods) in _IBC.items():
    for _pn, _i in _PN_IDX.items():
        EN1514_IBC[(_dn, _pn)] = {"d1": _id, "d2": _ods[_i], "confidence": "medium"}

# ----------------------------------------------------------------- ISO 273 (fine, medium, coarse) and ISO 898-1
ISO273.update({
    "M10": (10.5, 11, 12), "M12": (13, 13.5, 14.5), "M14": (15, 15.5, 16.5), "M16": (17, 17.5, 18.5), "M18": (19, 20, 21),
    "M20": (21, 22, 24), "M22": (23, 24, 26), "M24": (25, 26, 28), "M27": (28, 30, 32), "M30": (31, 33, 35),
    "M33": (34, 36, 38), "M36": (37, 39, 42),
})
for _k, (_d, _a) in {"M10": (10, 58.0), "M12": (12, 84.3), "M14": (14, 115), "M16": (16, 157), "M18": (18, 192), "M20": (20, 245),
                     "M22": (22, 303), "M24": (24, 353), "M27": (27, 459), "M30": (30, 561), "M33": (33, 694), "M36": (36, 817)}.items():
    METRIC_BOLTS[_k] = {"nominal_d_mm": _d, "stress_area_mm2": _a}

# Unified coarse inch bolts: As = 0.7854 (d - 0.9743/n)^2 in^2 (ASME B1.1 tensile stress area formula)
for _k, (_d_in, _tpi) in {"5/8": (0.625, 11), "3/4": (0.75, 10), "7/8": (0.875, 9), "1": (1.0, 8), "1-1/8": (1.125, 7)}.items():
    _as_in2 = 0.7854 * (_d_in - 0.9743 / _tpi) ** 2
    INCH_BOLTS[_k] = {"nominal_d_mm": round(_d_in * 25.4, 3), "stress_area_mm2": round(_as_in2 * 645.16, 1), "tpi": _tpi, "source": "ASME B1.1 stress-area formula As = 0.7854(d - 0.9743/n)^2"}

# ----------------------------------------------------------------- gasket factors (ASME VIII-1 Table 2-5.1, public reproduction)
GASKET_FACTORS.update({
    "fiber_sheet_2mm": {"m": 2.75, "y_mpa": 25.5, "description": "compressed non-asbestos fibre ~1.5-2 mm (proxy: 'asbestos with binder' 1/16 in row, y 3700 psi)", "proxy": True},
    "fiber_sheet_3mm": {"m": 2.00, "y_mpa": 11.0, "description": "compressed non-asbestos fibre 3 mm (proxy: 'asbestos with binder' 1/8 in row, y 1600 psi)", "proxy": True},
    "ptfe_sheet_3mm": {"m": 2.00, "y_mpa": 11.0, "description": "PTFE sheet 3 mm - no Table 2-5.1 row; 1/8 in sheet proxy, use manufacturer data (low confidence)", "proxy": True},
    "epdm_sheet_3mm": {"m": 0.50, "y_mpa": 0.0, "description": "elastomer without fabric, below 75 Shore A"},
    "spiral_wound_ss_graphite": {"m": 3.00, "y_mpa": 68.9, "description": "spiral wound stainless, filled (y 10000 psi; filler row is legacy asbestos-filled)", "proxy": True},
    "metal_jacketed_soft_steel": {"m": 3.75, "y_mpa": 52.4, "description": "flat metal jacketed, soft iron/steel (y 7600 psi)"},
})

# ----------------------------------------------------------------- ASME B16.5 Class 150 / 300 (inch values -> mm)
_ASME = {
    "150": {2: (6.00, 4.75, 4, 0.75, "5/8", 0.69), 3: (7.50, 6.00, 4, 0.75, "5/8", 0.88), 4: (9.00, 7.50, 8, 0.75, "5/8", 0.88),
            6: (11.00, 9.50, 8, 0.88, "3/4", 0.94), 8: (13.50, 11.75, 8, 0.88, "3/4", 1.06), 10: (16.00, 14.25, 12, 1.00, "7/8", 1.12),
            12: (19.00, 17.00, 12, 1.00, "7/8", 1.19)},
    "300": {2: (6.50, 5.00, 8, 0.75, "5/8", 0.81), 3: (8.25, 6.62, 8, 0.88, "3/4", 1.06), 4: (10.00, 7.88, 8, 0.88, "3/4", 1.19),
            6: (12.50, 10.62, 12, 0.88, "3/4", 1.38), 8: (15.00, 13.00, 12, 1.00, "7/8", 1.56), 10: (17.50, 15.25, 16, 1.12, "1", 1.81),
            12: (20.50, 17.75, 16, 1.25, "1-1/8", 1.94)},
}
for _cls, _rows in _ASME.items():
    for _nps, (od, bc, n, hole, b, tf) in _rows.items():
        ASME_B165[(_nps, _cls)] = {"OD": round(od * 25.4, 1), "BC": round(bc * 25.4, 1), "n": n, "hole": round(hole * 25.4, 1), "bolt": b, "tf_excl_rf_mm": round(tf * 25.4, 1), "confidence": "high"}
