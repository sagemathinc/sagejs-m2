#!/usr/bin/env python3
"""Derive required example foundations from the current tree."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[5]
need={"linearCodeRegistry":"HammingCode","golay":"GolayCode","syndromeDecoder":"Syndrome","lfsr":"lfsr_sequence","alphabeticStrings":"AlphabeticStrings","substitutionCipher":"SubstitutionCryptosystem","transpositionCipher":"TranspositionCryptosystem"}; text="\n".join(p.read_text(errors="ignore") for p in (ROOT/"src").rglob("*.py")); found={k:v in text for k,v in need.items()}; owned="src/lib/sage/coding" in (ROOT/".agents/lanes.json").read_text()
print(json.dumps({"schemaVersion":1,"requiredSymbols":need,"presentSymbols":found,"codingPackageOwned":owned,"decision":{"leafImplementationSound":all(found.values()) and owned,"reason":"ready" if all(found.values()) and owned else "Linear-code families, decoders, LFSR, string monoids, and classical cryptosystems are absent."}},indent=2,sort_keys=True))
