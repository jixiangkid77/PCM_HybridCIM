#!/usr/bin/env python3
"""
map_two_level.py   An estimate of a two-level encoding of the address map of E9.1.

The map of E9.1 holds one 40-bit word per entry of 25 weights (scripts/e9/e9_1_tables.py). Most
entries are uniform: they hold no protected weight (empty) or only protected weights (full; the
lanes past the fan-in of the last entry of an output in fc2 and fc3 hold no weight and do not
count). The two-level map keeps a 2-bit tag per entry (empty, full, mixed) and a word only for the
mixed entries:
  variant 1  37 bit per mixed entry (25 assignment bits and the 12-bit count), as in E9.1
  variant 2  25 bit per mixed entry (the AMU carries the count across every entry)
Variant 1 is stored with twenty tags in one 40-bit word, followed by one word per mixed entry, in
macros of the E9.2 organization (383 entries per macro, address 383 the parking word), so that its
area is a whole number of the measured macros of E9.5. The reads per inference are one per word
against the 2,483 lookups of E9.5, and D_ROM is scaled to first order at its present energy per
macro read (D_ROM over the 2,597 reads, lookups and parking reads); the parking reads are kept.
Tag decoding, the counts the AMU would carry, and the margin and read energy of the mixed words
are not modeled.

Inputs: data/rtl_inputs_<M>_v3 (slot tables), reports/e9/e9_5/e9_5_summary.json (macro area,
reads, D_ROM, protection area).
Usage (from the repository root):
  python3 scripts/analysis/map_two_level.py --paper2 . --out reports/analysis/map_two_level.json
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "e9"))
import e9_1_tables as T  # noqa: E402

TAG_BITS = 2
WORD_BITS = 40
TAGS_PER_WORD = WORD_BITS // TAG_BITS
FULL_WORD_BITS = 37        # 25 assignment bits + 12-bit count (3 constant bits not counted)
ASSIGN_BITS = 25


def classify(entries):
    kinds = {"empty": 0, "full": 0, "mixed": 0}
    per_layer = {}
    for x in entries:
        n_prot = sum(1 for k in range(x["nvalid"]) if x["sram"][k] != "ffff")
        kind = "empty" if n_prot == 0 else ("full" if n_prot == x["nvalid"] else "mixed")
        kinds[kind] += 1
        per_layer.setdefault(x["layer"], {"empty": 0, "full": 0, "mixed": 0})[kind] += 1
    return kinds, per_layer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper2", default=".")
    ap.add_argument("--models", default="A,B")
    ap.add_argument("--out", default="reports/analysis/map_two_level.json")
    a = ap.parse_args()
    s = json.load(open(os.path.join(a.paper2, "reports", "e9", "e9_5", "e9_5_summary.json")))
    macro_mm2 = s["rom"]["macro_mm2"]
    rom_mm2 = s["rom"]["model_mm2"]
    out = {"macro_mm2": macro_mm2, "rom_mm2": rom_mm2, "entries_per_macro": T.EPM, "models": {}}
    for M in a.models.split(","):
        entries = T.tables(os.path.join(a.paper2, "data", f"rtl_inputs_{M}_v3"))
        n = len(entries)
        n_weights = sum(x["nvalid"] for x in entries)
        kinds, per_layer = classify(entries)
        mixed = kinds["mixed"]
        bits_now = n * FULL_WORD_BITS
        bits_v1 = n * TAG_BITS + mixed * FULL_WORD_BITS
        bits_v2 = n * TAG_BITS + mixed * ASSIGN_BITS
        words_v1 = math.ceil(n / TAGS_PER_WORD) + mixed
        macros_v1 = math.ceil(words_v1 / T.EPM)
        area_v1 = macros_v1 * macro_mm2
        reads = s["reads"][M]
        lookups, parking = reads["lookups"], reads["parking"]
        d = s["d_rom"]["models"][M]
        drom = d["corrected_uJ"]
        per_read = drom / (lookups + parking)
        d_fall = per_read * (lookups - words_v1)
        prot_mm2 = s["area"][M]["protection_mm2"]
        r = {
            "entries": n, "weights": n_weights, **kinds, "uniform": kinds["empty"] + kinds["full"],
            "per_layer": per_layer,
            "bits_now": bits_now, "bits_per_weight_now": bits_now / n_weights,
            "bits_two_level": bits_v1, "bits_per_weight_two_level": bits_v1 / n_weights,
            "bits_two_level_25": bits_v2, "bits_per_weight_two_level_25": bits_v2 / n_weights,
            "tag_words": math.ceil(n / TAGS_PER_WORD), "words": words_v1, "macros": macros_v1,
            "rom_mm2": area_v1, "rom_mm2_now": rom_mm2, "area_gain_mm2": rom_mm2 - area_v1,
            "protection_mm2": prot_mm2, "area_gain_share_of_protection": (rom_mm2 - area_v1) / prot_mm2,
            "lookups_now": lookups, "parking_reads": parking, "read_fraction": words_v1 / lookups,
            "d_rom_uJ": drom, "d_rom_per_read_pJ": per_read * 1e6, "d_rom_fall_uJ": d_fall,
        }
        out["models"][M] = r
        print(f"model {M}: {n} entries, {n_weights} weights; empty {kinds['empty']}, full {kinds['full']}, "
              f"mixed {mixed} (uniform {r['uniform']} of {n})")
        for L in T.LAYERS:
            q = per_layer[L]
            print(f"   {L:5s} empty {q['empty']:5d} full {q['full']:3d} mixed {q['mixed']:4d}")
        print(f"   map now {bits_now:,} bit ({bits_now / n_weights:.2f} bit per weight)")
        print(f"   two-level, 37-bit words: {bits_v1:,} bit ({bits_v1 / n_weights:.2f} bit per weight)")
        print(f"   two-level, 25-bit words: {bits_v2:,} bit ({bits_v2 / n_weights:.2f} bit per weight)")
        print(f"   stored: {r['tag_words']} tag words + {mixed} words = {words_v1} words, {macros_v1} macros, "
              f"{area_v1:.3f} mm2 instead of {rom_mm2:.3f} mm2; gain {rom_mm2 - area_v1:.2f} mm2 = "
              f"{100 * (rom_mm2 - area_v1) / prot_mm2:.0f} % of the protection ({prot_mm2:.2f} mm2)")
        print(f"   reads {words_v1} of {lookups} lookups = {100 * words_v1 / lookups:.0f} %; D_ROM {drom:.5f} uJ over "
              f"{lookups + parking} reads = {per_read * 1e6:.1f} pJ per read; first-order fall "
              f"{d_fall:.3f} uJ")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
