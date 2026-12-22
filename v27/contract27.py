"""Independent V27 package and result checks. Review 05 dimensions are in native27.py."""

import ast
from acceptance import literals
from contract import require, sha
from contract20 import declaration

BASE = "5e19d5e112e881b382d1396d620b114c56bb5a3a6e1068e67f6b696e244d0b6b"
MACRO = "13a9aae6a68bf6bffc26c7a06f36dc449782be44c06d2f1d1e3fefdd004800e3"
MODES = ("Off", "Through", "Solid", "Former")


def package(original, candidate):
    require(sha(original) == BASE, "wrong V26 baseline")
    old, new = literals(original), literals(candidate)
    prior, current = old.pop("FIELDS"), new.pop("FIELDS")
    require(old == new, "changed V17 definition archive")
    require(
        ast.dump(declaration(original, "ACCESSORIES")) == ast.dump(declaration(candidate, "ACCESSORIES")),
        "changed V17 leg or collar",
    )
    expected = [(g, k, v) for g, _, rows in prior for k, _, v in rows] + [("FormerParameters", "BandWidth", 20.0)]
    require(
        sorted((g, k, v) for g, _, rows in current for k, _, v in rows) == sorted(expected), "control inventory"
    )
    require(ast.literal_eval(declaration(candidate, "UPPER_MODES")) == MODES, "former mode")
    require(sha(candidate) == MACRO, "unreviewed macro")


def assembly(row, full):
    require(
        row["full_height"] is full
        and row["grid"] == [3, 4]
        and row["solids"] == 28
        and row["pilots"] == 48
        and row["former_screws"] == row["fingers"] == row["panel_seats"] == 14
        and row["band_mm"] == 20
        and row["clashes"] == 0
        and row["boolean_pairs"] > 0
        and row["total_screws"] == row["shank_checks"] == 86
        and row["frame_screws"] == 40
        and row["plates"] == 8
        and row["flange_checks"] == 4
        and row["lower_gap_mm"] == (0 if full else 51),
        "incomplete assembly",
    )
