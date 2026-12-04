import json
import re
import subprocess
import sys
import unicodedata

import pytest

from convertu import cconv
from convertu.convertu import _default_json_path

# the bundled classification: the ISO 3166-1 list (alpha-2, alpha-3 and
# three-digit numeric codes, names in Russian, Czech, Chinese, English and
# French), the same file as the default dictionary of Stata's pyconvertu 1.4.2
# and cconv 1.1.3; Kosovo has no numeric code (an empty isoN). The regular
# expressions recognize the codes and the English and French names (FIELDS);
# the Czech, Russian and Chinese names are output fields only

FIELDS  = ("iso2", "iso3", "isoN", "name_en", "name_fr")
OUTPUTS = FIELDS + ("name_ru", "name_cs", "name_zh")
KEYS    = ["regex", "iso2", "iso3", "isoN", "name_ru", "name_cs", "name_zh",
           "name_en", "name_fr"]
RECORDS = cconv(dump=True)
INPUTS  = [(r[f], r) for r in RECORDS for f in FIELDS if r[f]]


def test_bundled_classification():
    assert len(RECORDS) == 250
    assert all(list(r) == KEYS for r in RECORDS)
    assert [r["iso3"] for r in RECORDS
            if not re.fullmatch(r"\d{3}", r["isoN"])] == ["XKX"]
    assert len(INPUTS) == 5 * 250 - 1
    assert len({r["iso3"] for r in RECORDS}) == 250
    info = cconv(info=True)
    assert [list(d) for d in info] == [["metadata"], ["sources"]]
    assert set(OUTPUTS) <= set(info[0]["metadata"])
    assert len(info[1]["sources"]) == 7


def test_every_code_and_name_matches_exactly_one_entry():
    compiled = [re.compile(r["regex"], re.I) for r in RECORDS]
    for s, r in INPUTS:
        hits = [i for i, p in enumerate(compiled) if p.search(s)]
        assert hits == [RECORDS.index(r)], s


@pytest.mark.parametrize("to", OUTPUTS)
def test_codes_and_names_convert_to_their_own_entry(to):
    out = cconv(to=to, text=[s for s, _ in INPUTS])
    assert out == [r[to] for _, r in INPUTS]


@pytest.mark.parametrize("form", ["NFD", "NFKD"])
def test_decomposed_input_is_matched_as_nfc(form):
    items = [(unicodedata.normalize(form, s), r) for s, r in INPUTS
             if unicodedata.normalize(form, s) == unicodedata.normalize("NFD", s)]
    assert sum(s != unicodedata.normalize("NFC", s) for s, _ in items) > 100
    assert cconv(to="iso3", text=[s for s, _ in items]) == \
           [r["iso3"] for _, r in items]
    assert cconv(to="iso3", text="Re\u0301union") == "REU"
    assert cconv(to="name_fr", text="Co\u0302te d'Ivoire") == \
           "Côte d'Ivoire (la)"


def test_czech_russian_chinese_names_are_output_fields():
    for f in ("name_ru", "name_zh"):                   # never recognized
        names = [r[f] for r in RECORDS]
        assert cconv(to="iso3", text=names) == names
    names = [r["name_cs"] for r in RECORDS]            # only if spelled like
    out   = cconv(to="iso3", text=names)               # the en/fr name
    hits  = [(o, r["iso3"]) for o, r in zip(out, RECORDS) if o != r["name_cs"]]
    assert len(hits) == 141 and all(o == i for o, i in hits)
    afg = RECORDS[[r["iso3"] for r in RECORDS].index("AFG")]
    assert cconv(to="name_ru", text=" Afghanistan ") == afg["name_ru"]
    assert cconv(to="name_zh", text="004") == afg["name_zh"]
    assert cconv(to="name_cs", text="AF") == afg["name_cs"]


def test_outer_whitespace_is_ignored():
    pads = [" ", "\t", "\u00a0", "\u3000", "\x1c", " \n "]
    for p in pads:
        assert cconv(to="iso3", text=p + "Czechia" + p) == "CZE"
        assert cconv(to="isoN", text=p + "AF" + p) == "004"
    assert cconv(to="iso3", text=[" " + s + " " for s, _ in INPUTS]) == \
           [r["iso3"] for _, r in INPUTS]


def test_unmatched_input_is_returned_unchanged():
    items = ["", "Atlantis", "  Atlantis  ", "Re\u0301publique de Nulle Part",
             "XX", "999", "AF\nAtlantis", "Atlantis\nAF"]
    assert cconv(to="iso3", text=items) == items
    assert cconv(to="iso3", text="Atlantis") == "Atlantis"
    assert cconv(to="isoN", text="Kosovo") == ""
    assert cconv(to="iso3", text=None) == []


def test_case_insensitive_first_match():
    assert cconv(to="iso3", text=["czechia", "CZECHIA", "cze", "Cz"]) == \
           ["CZE"] * 4
    assert cconv(to="iso3", text=["ÉTATS-UNIS D'AMÉRIQUE", "états-unis"]) == \
           ["USA", "USA"]


def test_custom_data_and_json_writer(tmp_path):
    with open(_default_json_path(), encoding="utf-8") as f:
        text = f.read()
    data = json.loads(text)
    out  = tmp_path / "classification.json"
    assert cconv(data=data, json_file=str(out)) == str(out)
    assert out.read_text(encoding="utf-8") == text       # byte-identical
    small = [{"regex": r"^(.*\bfoo\b.*|\s*\"q\"\s*)$", "code": "F"},
             {"metadata": {"code": "a code"}},
             {"sources": ["[https://example.org](Example)"]}]
    cconv(data=small, json_file=str(out))
    assert json.loads(out.read_text(encoding="utf-8")) == small
    assert cconv(json_file=str(out), to="code",
                 text=["a foo b", ' "q" ', "food"]) == ["F", "F", "food"]
    assert cconv(data=small, to="code", text="foo") == "F"


def test_cli():
    run = subprocess.run([sys.executable, "-m", "convertu", "-t", "iso3",
                          " Czechia ", "Slovaquie", "Atlantis"],
                         capture_output=True, text=True, check=True)
    assert run.stdout.splitlines() == ["CZE", "SVK", "Atlantis"]
