import errno
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from   pathlib import Path

import pytest

from convertu import cconv, convertu, check_classification, ConvertUError
from convertu.convertu import _default_json_path

# the bundled classification: the ISO 3166-1 list (alpha-2, alpha-3, and
# three-digit numeric codes, names in English, French, Spanish, Russian,
# Czech, Arabic, and Chinese), the same file as the default dictionary of
# Stata's pyconvertu 1.5.0 and cconv 1.2.0; Kosovo has no numeric code (an
# empty isoN). The regular expressions recognize the codes and the names in
# all seven languages (FIELDS); every field is also an output field

NAMES   = ("name_en", "name_fr", "name_es", "name_ru", "name_cs", "name_ar",
           "name_zh")
FIELDS  = ("iso2", "iso3", "isoN") + NAMES
OUTPUTS = FIELDS
KEYS    = ["regex", *FIELDS]
RECORDS = cconv(dump=True)
INPUTS  = [(r[f], r) for r in RECORDS for f in FIELDS if r[f]]

# the ancillary classifications installed beside it, with their numbers of
# records, fields, and sources; json_file= reads them like any other file

FOLDER  = Path(str(_default_json_path())).parent
OTHERS  = {"iso0639-2_all":     (487,  9, 7),
           "iso4217-2026_all":  (182, 11, 8),
           "isogroups-eu_ea":   ( 28, 17, 9),
           "isogroups-imf_weo": (196, 19, 5),
           "isogroups-un_m49":  (251, 37, 4)}

# a small classification and invalid ones, keyed by the expected message,
# shared by check_classification() and the `data` argument of cconv()
MD, SRC = {"code": "a code"}, ["[https://example.org](Example)"]
REC     = [{"regex": "^(x)$", "code": "X"}]
BAD     = {
    "`data` must be a list or a dict":       "text",
    "a dict `data` needs the keys `records`, `metadata`, and `sources`":
                                             {"metadata": MD, "sources": SRC},
    "exactly one `metadata`":                REC + [{"sources": SRC}],
    "exactly one `sources`":                 REC + [{"metadata": MD},
                                                    {"sources": SRC},
                                                    {"sources": SRC}],
    "`metadata` must be a non-empty dict":   REC + [{"metadata": {}},
                                                    {"sources": SRC}],
    "`sources` must be a non-empty list of strings":
                                             REC + [{"metadata": MD},
                                                    {"sources": [1]}],
    "need at least one record":              [{"metadata": MD},
                                              {"sources": SRC}],
    "a record cannot have a `metadata` or `sources` key":
                                             {"records": [{**REC[0],
                                                           "metadata": MD}],
                                              "metadata": MD,
                                              "sources": SRC},
    "at least one record needs non-empty `regex`":
                                             [{"regex": "", "code": "X"},
                                              {"metadata": MD},
                                              {"sources": SRC}],
}
WRAP    = [{"metadata": {"out": "a value"}}, {"sources": SRC}]
ROOT    = Path(__file__).resolve().parents[1]
POSIX   = os.name != "nt"                            # permission bits, folders
ADMIN   = hasattr(os, "geteuid") and os.geteuid() == 0  # root can write


def _cli(*args, stdin=b"", env=None):
    """Run the command `cconv` (python -m convertu); return the exit status,
    the standard output (with LF line breaks), and the standard error."""
    run = subprocess.run([sys.executable, "-m", "convertu", *args],
                         input=stdin, capture_output=True, cwd=ROOT,
                         env=None if env is None else {**os.environ, **env})
    return (run.returncode,
            run.stdout.decode("utf-8").replace(os.linesep, "\n"),
            run.stderr.decode("utf-8").replace(os.linesep, "\n"))


def test_bundled_classification():
    assert len(RECORDS) == 250
    assert all(list(r) == KEYS for r in RECORDS)
    assert [r["iso3"] for r in RECORDS
            if not re.fullmatch(r"\d{3}", r["isoN"])] == ["XKX"]
    assert len(INPUTS) == 10 * 250 - 1
    assert len({r["iso3"] for r in RECORDS}) == 250
    info = cconv(info=True)
    assert [list(d) for d in info] == [["metadata"], ["sources"]]
    assert set(OUTPUTS) <= set(info[0]["metadata"])
    assert len(info[1]["sources"]) == 4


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
             if unicodedata.normalize(form, s) ==
             unicodedata.normalize("NFD", s)]
    assert sum(s != unicodedata.normalize("NFC", s) for s, _ in items) > 100
    assert cconv(to="iso3", text=[s for s, _ in items]) == \
           [r["iso3"] for _, r in items]
    assert cconv(to="iso3", text="Re\u0301union") == "REU"
    assert cconv(to="name_fr", text="Co\u0302te d'Ivoire") == \
           "Côte d'Ivoire (la)"


def test_names_in_all_seven_languages_are_recognized():
    for f in NAMES:                                    # each name leads to
        names = [r[f] for r in RECORDS]                # its own entry alone
        assert cconv(to="iso3", text=names) == [r["iso3"] for r in RECORDS]
    afg = RECORDS[[r["iso3"] for r in RECORDS].index("AFG")]
    assert cconv(to="name_ru", text=" Afghanistan ") == afg["name_ru"]
    assert cconv(to="name_zh", text="004") == afg["name_zh"]
    assert cconv(to="name_cs", text="AF") == afg["name_cs"]
    assert cconv(to="name_ar", text="Афганистан") == afg["name_ar"]
    assert cconv(to="name_es", text="阿富汗") == afg["name_es"]
    assert cconv(to="name_en", text="أفغانستان") == "Afghanistan"
    assert cconv(to="iso2", text="Afghánistán") == "AF"


@pytest.mark.parametrize("name", sorted(OTHERS))
def test_ancillary_classifications(name):
    path    = str(FOLDER / (name + ".json"))
    records = cconv(json_file=path, dump=True)
    info    = cconv(json_file=path, info=True)
    keys    = list(records[0])
    fields  = [k for k in keys if k in FIELDS]         # codes and names
    assert (len(records), len(keys) - 1, len(info[1]["sources"])) == \
           OTHERS[name]
    assert keys[0] == "regex" and all(list(r) == keys for r in records)
    assert all(type(v) is str for r in records for v in r.values())
    assert [list(d) for d in info] == [["metadata"], ["sources"]]
    assert set(keys[1:]) <= set(info[0]["metadata"])
    assert set(NAMES) < set(keys) and len({r["iso3"] for r in records}) == \
           len(records)
    compiled = [re.compile(r["regex"], re.I) for r in records]
    shared   = []                                      # a code of two entries
    for i, r in enumerate(records):
        for s in (r[f] for f in fields if r[f]):
            hits = [j for j, p in enumerate(compiled) if p.search(s)]
            if hits != [i]:
                shared.append((r["iso3"], s, records[hits[0]]["iso3"]))
    assert shared == ([("ANG", "532", "XCG")] if name.startswith("iso4217")
                      else [])                         # a withdrawn code
    for f in keys[1:]:
        items = [(r[g], r[f]) for r in records for g in fields
                 if r[g] and (r["iso3"], r[g]) != ("ANG", "532")]
        assert cconv(json_file=path, to=f, text=[s for s, _ in items]) == \
               [v for _, v in items]


def test_ancillary_classifications_are_the_only_other_files():
    found = sorted(p.name for p in FOLDER.glob("*.json"))
    assert found == sorted(["classification.json"] +
                           [name + ".json" for name in OTHERS])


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
    assert out.read_bytes() == text.encode("utf-8")      # byte-identical, LF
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
                         capture_output=True, text=True, check=True, cwd=ROOT)
    assert run.stdout.splitlines() == ["CZE", "SVK", "Atlantis"]
    assert _cli("-t", "iso3", " Atlantis ", "") == (0, " Atlantis \n\n", "")
    assert _cli("--info", "--dump")[1] == _cli("--info")[1]   # --info first


def test_cli_stdin_keeps_every_line():
    # only the line break (LF or CR LF) is removed: blank, whitespace-only,
    # and padded lines are kept, so the output lines align with the input
    stdin = b"AF\r\n\n  \n Atlantis \r\nC\xc3\xb4te d'Ivoire\nCzechia"
    assert _cli("-t", "iso3", stdin=stdin) == \
           (0, "AFG\n\n  \n Atlantis \nCIV\nCZE\n", "")
    assert _cli("-t", "iso3", stdin=b"\n") == (0, "\n", "")
    assert _cli("-t", "iso3", stdin=b"a\rb\n") == (0, "a\rb\n", "")


def test_cli_errors(tmp_path):
    latin1 = tmp_path / "latin1.json"
    latin1.write_bytes(b'[{"regex": "^a$", "out": "\xe9"}, '
                       b'{"metadata": {"out": "v"}}, {"sources": ["x"]}]')
    absent = tmp_path / "absent.json"
    for args, msg in [
        (("-s", str(absent), "-t", "iso3", "AF"),
         f"Classification file not found: {absent}"),
        (("-s", str(absent), "--info"),
         f"Classification file not found: {absent}"),
        (("-s", str(latin1), "-t", "out", "a"),
         f"Invalid JSON in {latin1}: not valid UTF-8"),
        (("AF",), "--to/-t is required unless using --info or --dump"),
        (("-t", "iso3"), "provide at least one input text (args or STDIN)"),
    ]:
        assert _cli(*args) == (1, "", f"error: {msg}\n")      # no traceback
    status, out, err = _cli("-t", "iso3", stdin=b"AF\n\xe9\n",
                            env={"PYTHONIOENCODING": "utf-8"})
    assert (status, out) == (1, "")
    assert err == "error: the standard input cannot be decoded as utf-8: " \
                  "invalid continuation byte\n"
    status, out, err = _cli("--unknown")
    assert status == 2 and "unrecognized arguments" in err


def test_cli_prints_one_line_per_input(tmp_path):
    f = tmp_path / "values.json"
    cconv(data=[{"regex": "^a$", "out": [1, 2]}] + WRAP, json_file=str(f))
    assert _cli("-s", str(f), "-t", "out", "a") == (0, "[1, 2]\n", "")
    assert _cli("-s", str(f), "-t", "out", "a", "b") == (0, "[1, 2]\nb\n", "")


def test_failed_write_leaves_an_existing_file_unchanged(tmp_path):
    dest = tmp_path / "existing.json"
    assert cconv(data=REC + WRAP, json_file=str(dest)) == str(dest)
    before = dest.read_bytes()
    loop = []
    loop.append(loop)
    for value, reason in [({42}, "Object of type set is not JSON "
                                 "serializable"),
                          ("\ud800", "surrogates not allowed"),
                          (loop,  "Circular reference detected")]:
        bad = [{"regex": "a", "out": value}] + WRAP
        assert check_classification(bad) is True     # a structural check only
        with pytest.raises(ConvertUError) as e:
            cconv(data=bad, json_file=str(dest))
        assert str(e.value).startswith(f"Unable to write to {dest}: ")
        assert reason in str(e.value)
        assert dest.read_bytes() == before           # not opened, not touched
        new = tmp_path / "new.json"
        with pytest.raises(ConvertUError, match="^Unable to write to "):
            cconv(data=bad, json_file=str(new))
        assert not new.exists()
    folder = tmp_path / "none" / "x.json"            # no such folder
    with pytest.raises(ConvertUError, match="^Unable to write to "):
        cconv(data=REC + WRAP, json_file=str(folder))


def test_written_file_path_is_returned(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    out = cconv(data=REC + WRAP, json_file="~/written.json")
    assert out == str(tmp_path / "written.json")     # `~` expanded
    assert cconv(json_file=out, to="code", text="x") == "X"


def test_invalid_utf8_file(tmp_path):
    f = tmp_path / "latin1.json"
    for raw in (b"\xe9", b"\xed\xa0\x80"):           # Latin-1, a surrogate
        f.write_bytes(b'[{"regex": "^a$", "out": "' + raw + b'"}, '
                      b'{"metadata": {"out": "v"}}, {"sources": ["x"]}]')
        for kwargs in ({"to": "out", "text": "a"}, {"info": True},
                       {"dump": True}):
            with pytest.raises(ConvertUError) as e:
                cconv(json_file=str(f), **kwargs)
            assert str(e.value) == f"Invalid JSON in {f}: not valid UTF-8"


def test_duplicate_keys_keep_the_last_value(tmp_path):
    f = tmp_path / "duplicates.json"
    f.write_text('[{"regex": "^b$", "regex": "^a$", "out": "first", '
                 '"out": "last"}, {"metadata": {"out": "v"}}, '
                 '{"sources": ["x"]}]', encoding="utf-8")
    assert cconv(json_file=str(f), to="out", text=["a", "b"]) == ["last", "b"]


def test_zero_width_match_counts():
    data = [{"regex": "(?=a)", "out": "HIT"}] + WRAP
    assert cconv(data=data, to="out", text=["a", "b", "ba"]) == \
           ["HIT", "b", "HIT"]


def test_named_characters_in_patterns():
    data = [{"regex": r"^caf\N{LATIN SMALL LETTER E WITH ACUTE}$",
             "out": "X"}] + WRAP
    assert cconv(data=data, to="out",
                 text=["caf\u00e9", "CAF\u00c9", "cafe\u0301", "cafe"]) == \
           ["X", "X", "X", "cafe"]


def test_values_are_returned_as_stored(tmp_path):
    values = [1, 1.5, 1e-09, True, {"x": 1, "y": [1, "a"]}, [1, 2], "s", None]
    data   = [{"regex": f"^v{i}$", "out": v}
              for i, v in enumerate(values)] + WRAP
    text   = [f"v{i}" for i in range(len(values))]
    f      = tmp_path / "values.json"
    cconv(data=data, json_file=str(f))
    for kwargs in ({"data": data}, {"json_file": str(f)}):
        out = cconv(to="out", text=text, **kwargs)
        assert out == values[:-1] + ["v7"]           # null: the input
        assert [type(v) for v in out] == [int, float, float, bool, dict,
                                          list, str, str]
        assert cconv(to="out", text="v4", **kwargs) == values[4]


def test_convertu_alias():
    import importlib
    import convertu.convertu as module                 # still the submodule
    assert module is importlib.import_module("convertu.convertu")
    assert module.cconv is cconv and callable(convertu)
    assert convertu(to="iso3", text=["Tch\u00e9quie", "SK"]) == ["CZE", "SVK"]


def test_check_classification():
    with open(_default_json_path(), encoding="utf-8") as f:
        data = json.load(f)
    assert check_classification(data) is True          # shape A (bundled)
    assert check_classification({"records": REC, "metadata": MD,
                                 "sources": SRC}) is True      # shape B
    assert check_classification({"records": REC, "metadata": MD,
                                 "sources": SRC[0]}) is True   # one string
    assert check_classification(REC + [{"metadata": MD},
                                       {"sources": SRC}]) is True
    for msg, x in BAD.items():
        with pytest.raises(ConvertUError, match=re.escape(msg)):
            check_classification(x)
    with pytest.raises(ConvertUError, match="non-empty list of strings"):
        check_classification({"records": REC, "metadata": MD, "sources": []})


def test_data_is_checked_like_check_classification(tmp_path):
    shape_b = {"records": REC, "metadata": MD, "sources": SRC[0]}
    assert cconv(data=shape_b, to="code", text="x") == "X"   # shape B
    assert cconv(data=shape_b, info=True) == [{"metadata": MD},
                                              {"sources": SRC}]
    assert cconv(data=shape_b, dump=True) == REC
    out = tmp_path / "b.json"                    # written as shape A
    assert cconv(data=shape_b, json_file=str(out)) == str(out)
    assert json.loads(out.read_text(encoding="utf-8")) == \
           REC + [{"metadata": MD}, {"sources": SRC}]
    assert cconv(json_file=str(out), to="code", text="X") == "X"
    junk = REC + ["junk", {"metadata": MD}, {"sources": SRC}]
    assert cconv(data=junk, to="code", text="x") == "X"      # ignored
    one  = REC + [{"metadata": MD}, {"sources": SRC[0]}]     # one string
    assert cconv(data=one, info=True)[1] == {"sources": SRC}
    for msg, x in BAD.items():
        with pytest.raises(ConvertUError, match=re.escape(msg)):
            cconv(data=x, to="code", text="x")


def test_classification_file_errors(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"a": ', encoding="utf-8")
    obj = tmp_path / "obj.json"
    obj.write_text('{"regex": "^cz$", "iso3": "CZE"}', encoding="utf-8")
    for f, msg in [(tmp_path / "none.json", "Classification file not found"),
                   (bad, "Invalid JSON in"),
                   (obj, "Mapping JSON must be a list of objects")]:
        with pytest.raises(ConvertUError, match=msg):
            cconv(json_file=str(f), to="iso3", text="CZ")


def test_a_record_cannot_have_a_wrapper_key(tmp_path):
    msg = "a record cannot have a `metadata` or `sources` key"
    d = {"records": [{"regex": "a", "x": "X", "metadata": {"note": "user"}}],
         "metadata": {"x": "label"}, "sources": ["s"]}
    out = tmp_path / "out.json"
    for x in (d, {**d, "records": [{"regex": "a", "x": "X", "sources": ["s"]},
                                   {"regex": "b", "x": "Y"}]}):
        with pytest.raises(ConvertUError) as e:
            check_classification(x)
        assert str(e.value) == msg
        for kwargs in ({"to": "x", "text": "a"}, {"info": True},
                       {"dump": True}, {"json_file": str(out)}):
            with pytest.raises(ConvertUError) as e:
                cconv(data=x, **kwargs)
            assert str(e.value) == msg
        assert not out.exists()                      # nothing written
    dest = tmp_path / "existing.json"                # an existing file
    cconv(data=REC + WRAP, json_file=str(dest))
    before = dest.read_bytes()
    with pytest.raises(ConvertUError, match=re.escape(msg)):
        cconv(data=d, json_file=str(dest))
    assert dest.read_bytes() == before
    # the order of the checks: after "need at least one record", before
    # "at least one record needs non-empty `regex`"
    with pytest.raises(ConvertUError, match="^need at least one record$"):
        check_classification({**d, "records": []})
    with pytest.raises(ConvertUError, match=re.escape(msg)):
        check_classification({**d, "records": [{"regex": "", "sources": "s"}]})
    # the list shape is unchanged: an element with such a key is the wrapper
    shape_a = [{"regex": "a", "x": "X"}, {"metadata": {"x": "label"}},
               {"sources": ["s"], "regex": "a", "x": "Y"}]
    assert check_classification(shape_a) is True
    assert cconv(data=shape_a, to="x", text="a") == "X"


def test_nan_and_infinity_are_refused_when_reading(tmp_path):
    f = tmp_path / "nonjson.json"
    for token, where in [("NaN",       '"other": NaN'),
                         ("Infinity",  '"v": Infinity'),
                         ("-Infinity", '"v": [1, -Infinity]')]:
        f.write_text('[{"regex": "^a$", ' + where + ', "x": "ACCEPTED"}, '
                     '{"metadata": {"x": "x"}}, {"sources": ["s"]}]',
                     encoding="utf-8")
        for kwargs in ({"to": "x", "text": "a"}, {"info": True},
                       {"dump": True}):
            with pytest.raises(ConvertUError) as e:
                cconv(json_file=str(f), **kwargs)
            assert str(e.value) == \
                   f"Invalid JSON in {f}: {token} is not valid JSON"
        assert _cli("-s", str(f), "-t", "x", "a") == \
               (1, "", f"error: Invalid JSON in {f}: {token} is not valid "
                       "JSON\n")
        assert _cli("-s", str(f), "--info")[0] == 1
    f.write_text('[{"regex": "^a$", "x": "NaN", "y": 1e-08}, '
                 '{"metadata": {"x": "x"}}, {"sources": ["s"]}]',
                 encoding="utf-8")                   # a string is fine
    assert cconv(json_file=str(f), to="x", text="a") == "NaN"


def test_nan_and_infinity_are_refused_when_writing(tmp_path):
    nan, inf = float("nan"), float("inf")
    dest = tmp_path / "existing.json"
    dest.write_text("[]", encoding="utf-8")
    new  = tmp_path / "new.json"
    for bad in ([{"regex": "a", "x": "A", "v": nan}] + WRAP,
                [{"regex": "a", "x": "A", "v": [1, {"w": inf}]}] + WRAP,
                [{"regex": "a", "x": -inf}] + WRAP,
                [{"regex": "a", "x": "A"}, {"metadata": {"x": nan}},
                 {"sources": SRC}],
                {"records": [{"regex": "a", "x": "A", nan: "key"}],
                 "metadata": MD, "sources": SRC}):
        assert check_classification(bad) is True     # a structural check only
        for target in (dest, new):
            with pytest.raises(ConvertUError) as e:
                cconv(data=bad, json_file=str(target))
            assert str(e.value) == f"Unable to write to {target}: NaN and " \
                                   "Infinity are not valid JSON"
        assert dest.read_text(encoding="utf-8") == "[]"   # not opened
        assert not new.exists()
    data = [{"regex": "a", "x": nan}, {"regex": "b", "x": -inf}] + WRAP
    out  = cconv(data=data, to="x", text=["a", "b"])  # in memory: unchanged
    assert out[0] != out[0] and out[1] == -inf


def test_complex_numbers_are_refused_when_writing(tmp_path):
    nan  = float("nan")
    try:                                             # other complex types
        import numpy
        others = [numpy.complex64(1j), numpy.complex128(complex(nan, 1))]
    except ImportError:
        others = []
    dest = tmp_path / "existing.json"
    dest.write_bytes(b"ORIGINAL")
    new  = tmp_path / "new.json"
    for bad in ([{"regex": "a", "x": 1j}] + WRAP,
                [{"regex": "a", "x": "A", "v": [1, {"w": complex(nan, 0)}]}] +
                WRAP,                                # a NaN part
                [{"regex": "a", "x": "A", "v": nan, "w": (1, 2 + 3j)}] +
                WRAP,                                # after a NaN: still this
                [{"regex": "a", "x": "A"}, {"metadata": {"x": 1j}},
                 {"sources": SRC}],
                {"records": [{"regex": "a", "x": "A", 2j: "key"}],
                 "metadata": MD, "sources": SRC}) + tuple(
                [{"regex": "a", "x": v}] + WRAP for v in others):
        assert check_classification(bad) is True     # a structural check only
        for target in (dest, new):
            with pytest.raises(ConvertUError) as e:
                cconv(data=bad, json_file=str(target))
            assert str(e.value) == f"Unable to write to {target}: complex " \
                                   "numbers are not valid JSON"
        assert dest.read_bytes() == b"ORIGINAL"        # nothing written
        assert sorted(os.listdir(tmp_path)) == ["existing.json"]
    data = [{"regex": "a", "x": 1j}] + WRAP
    assert cconv(data=data, to="x", text="a") == 1j   # in memory: unchanged


@pytest.mark.parametrize("step", ["write", "rename"])
def test_failed_write_leaves_no_trace(tmp_path, monkeypatch, step):
    # an I/O error after the temporary file was written (half of the text,
    # or all of it before the rename): an existing file keeps its bytes, no
    # new file is created, and the temporary file is removed
    data, written = cconv(dump=True) + cconv(info=True), []
    if  step == "write":
        fdopen = os.fdopen
        class HalfFile:                              # writes half, then fails
            def __init__(self, f):
                self.f = f
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                self.f.close()
            def write(self, b):
                self.f.write(b[:len(b) // 2])
                self.f.flush()
                written.extend(p for p in tmp_path.iterdir()
                               if p.name.endswith(".tmp"))
                raise OSError(errno.EFBIG, os.strerror(errno.EFBIG))
        monkeypatch.setattr(os, "fdopen",
                            lambda fd, *a, **k: HalfFile(fdopen(fd, *a, **k)))
        reason = os.strerror(errno.EFBIG)
    else:
        def rename(src, dst):                        # the rename fails
            written.append(Path(src))
            assert Path(src).parent == Path(dst).parent   # the same folder
            assert json.loads(Path(src).read_text(encoding="utf-8")) == data
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        monkeypatch.setattr(os, "replace", rename)
        reason = os.strerror(errno.EIO)
    dest, new = tmp_path / "existing.json", tmp_path / "new.json"
    dest.write_bytes(b"ORIGINAL")
    for target in (dest, new):
        with pytest.raises(ConvertUError) as e:
            cconv(data=data, json_file=str(target))
        assert str(e.value) == f"Unable to write to {target}: {reason}"
    assert len(written) == 2                         # it was there, ...
    assert dest.read_bytes() == b"ORIGINAL"
    assert sorted(os.listdir(tmp_path)) == ["existing.json"]   # ... now gone
    monkeypatch.undo()                               # the same, unhindered
    assert cconv(data=data, json_file=str(dest)) == str(dest)
    assert dest.read_bytes() == Path(_default_json_path()).read_bytes()


def test_symbolic_link_is_written_through(tmp_path):
    real, link = tmp_path / "real.json", tmp_path / "link.json"
    real.write_bytes(b"ORIGINAL")
    try:
        os.symlink("real.json", link)                # relative, as ln -s
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created here")
    assert cconv(data=REC + WRAP, json_file=str(link)) == str(link)
    assert link.is_symlink() and os.readlink(link) == "real.json"
    assert json.loads(real.read_text(encoding="utf-8")) == REC + WRAP
    os.symlink("target.json", tmp_path / "dangling.json")    # no file yet
    cconv(data=REC + WRAP, json_file=str(tmp_path / "dangling.json"))
    assert (tmp_path / "dangling.json").is_symlink()
    assert json.loads((tmp_path / "target.json").read_text("utf-8")) == \
           REC + WRAP
    assert sorted(os.listdir(tmp_path)) == ["dangling.json", "link.json",
                                            "real.json", "target.json"]
    if  POSIX and not ADMIN:                         # the temporary file goes
        a, b = tmp_path / "a", tmp_path / "b"        # to the folder of the
        a.mkdir()                                    # file, not of the link
        b.mkdir()
        (b / "x.json").write_bytes(b"ORIGINAL")
        os.symlink(b / "x.json", a / "x.json")
        a.chmod(0o555)
        try:
            cconv(data=REC + WRAP, json_file=str(a / "x.json"))
        finally:
            a.chmod(0o755)
        assert json.loads((b / "x.json").read_text("utf-8")) == REC + WRAP
        assert os.listdir(a) == os.listdir(b) == ["x.json"]


@pytest.mark.skipif(ADMIN, reason="the administrator can write any file")
def test_read_only_file_is_refused(tmp_path):
    dest = tmp_path / "read_only.json"
    dest.write_bytes(b"ORIGINAL")
    dest.chmod(0o444)
    links = []
    try:
        os.symlink("read_only.json", tmp_path / "link.json")
        links.append(tmp_path / "link.json")
    except (OSError, NotImplementedError):
        pass
    try:
        for target in [dest] + links:                # no rename over it
            with pytest.raises(ConvertUError) as e:
                cconv(data=REC + WRAP, json_file=str(target))
            assert str(e.value) == f"Unable to write to {target}: " \
                                   f"{os.strerror(errno.EACCES)}"
            assert dest.read_bytes() == b"ORIGINAL"
            assert not os.access(dest, os.W_OK)
    finally:
        dest.chmod(0o644)
    assert sorted(os.listdir(tmp_path)) == sorted(
        ["read_only.json"] + [p.name for p in links])
    if  POSIX:                                       # a folder that cannot be
        folder = tmp_path / "locked"                 # written: no temporary
        folder.mkdir()                               # file, so no write
        (folder / "x.json").write_bytes(b"ORIGINAL")
        folder.chmod(0o555)
        try:
            with pytest.raises(ConvertUError) as e:
                cconv(data=REC + WRAP, json_file=str(folder / "x.json"))
        finally:
            folder.chmod(0o755)
        assert str(e.value) == f"Unable to write to {folder / 'x.json'}: " \
                               f"{os.strerror(errno.EACCES)}"
        assert (folder / "x.json").read_bytes() == b"ORIGINAL"
        assert os.listdir(folder) == ["x.json"]


@pytest.mark.skipif(not POSIX, reason="Windows keeps only a read-only flag")
def test_permission_bits_are_kept(tmp_path):
    for mode in (0o600, 0o640, 0o604, 0o664, 0o755):
        dest = tmp_path / f"mode{mode:o}.json"
        dest.write_bytes(b"ORIGINAL")
        dest.chmod(mode)
        assert cconv(data=REC + WRAP, json_file=str(dest)) == str(dest)
        assert stat.S_IMODE(dest.stat().st_mode) == mode
        assert json.loads(dest.read_text(encoding="utf-8")) == REC + WRAP
    umask = os.umask(0o027)                          # a new file: as open()
    try:
        cconv(data=REC + WRAP, json_file=str(tmp_path / "new.json"))
    finally:
        os.umask(umask)
    assert stat.S_IMODE((tmp_path / "new.json").stat().st_mode) == 0o640
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".tmp")]


@pytest.mark.skipif(not POSIX, reason="Windows resolves `..` as text")
def test_a_link_the_os_cannot_follow_is_refused(tmp_path):
    # a link is followed one hop at a time with its text as written (no
    # realpath): `absent/..` with no folder `absent` and a final "/" are
    # left to the OS, which refuses them, so the file `victim` keeps its
    # bytes, as it does for a destination given with a final "/"
    victim = tmp_path / "victim"
    victim.write_bytes(b"ORIGINAL")
    links = {"link": "absent/../victim", "slashlink": "victim/",
             "newslash": "new/", "abslink": f"{tmp_path}/absent/../victim"}
    try:
        for name, text in links.items():
            os.symlink(text, tmp_path / name)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created here")
    before = sorted(os.listdir(tmp_path))
    for dest, err in ((tmp_path / "link", errno.ENOENT),
                      (tmp_path / "abslink", errno.ENOENT),
                      (tmp_path / "slashlink", errno.ENOTDIR),
                      (tmp_path / "newslash", errno.ENOENT),  # no final name
                      (f"{victim}/", errno.ENOTDIR),
                      (f"{tmp_path / 'new'}/", errno.ENOENT)):
        with pytest.raises(ConvertUError) as e:
            cconv(data=REC + WRAP, json_file=str(dest))
        assert str(e.value) == f"Unable to write to {dest}: " \
                               f"{os.strerror(err)}"
        assert victim.read_bytes() == b"ORIGINAL"
        assert sorted(os.listdir(tmp_path)) == before  # no temporary file
    for name, text in links.items():
        assert os.readlink(tmp_path / name) == text  # the links stay


def test_a_chain_of_up_to_40_links_is_followed(tmp_path):
    # 40 links at most, as in rconvertu: 32 (the limit of macOS) and 40
    # (that of Linux) work, 41 are too many levels, as is a loop
    target = tmp_path / "target"
    target.write_bytes(b"ORIGINAL")
    try:
        os.symlink("target", tmp_path / "1")
        for i in range(2, 42):                       # i -> i - 1 -> ... -> 1
            os.symlink(str(i - 1), tmp_path / str(i))
        os.symlink("loop2", tmp_path / "loop1")
        os.symlink("loop1", tmp_path / "loop2")
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created here")
    names = sorted(os.listdir(tmp_path))
    for n in (32, 40):
        target.write_bytes(b"ORIGINAL")
        assert cconv(data=REC + WRAP, json_file=str(tmp_path / str(n))) == \
               str(tmp_path / str(n))
        assert json.loads(target.read_text(encoding="utf-8")) == REC + WRAP
        assert (tmp_path / str(n)).is_symlink()
    target.write_bytes(b"ORIGINAL")
    for dest in (tmp_path / "41", tmp_path / "loop1"):
        with pytest.raises(ConvertUError) as e:
            cconv(data=REC + WRAP, json_file=str(dest))
        assert str(e.value) == f"Unable to write to {dest}: " \
                               f"{os.strerror(errno.ELOOP)}"
    assert target.read_bytes() == b"ORIGINAL"
    assert sorted(os.listdir(tmp_path)) == names     # no temporary file
    assert os.readlink(tmp_path / "41") == "40"


@pytest.mark.skipif(not POSIX, reason="Windows keeps only a read-only flag")
def test_temporary_file_is_private_while_it_holds_data(tmp_path, monkeypatch):
    # replacing a file: the temporary file is created owner-only (0o600)
    # and gets the bits of the file only after it was written and closed;
    # a new file: 0o666 less the umask (its final mode) from the start
    modes, fdopen, replace = [], os.fdopen, os.replace
    class Spy:                                       # the mode once written
        def __init__(self, f):
            self.f = f
        def __enter__(self):
            return self
        def __exit__(self, *exc):
            self.f.close()
        def write(self, b):
            n = self.f.write(b)
            self.f.flush()
            st = os.fstat(self.f.fileno())
            modes.append(("written", stat.S_IMODE(st.st_mode), st.st_size))
            return n
    def spy_replace(src, dst):                       # the mode at the rename
        st = os.stat(src)
        modes.append(("renamed", stat.S_IMODE(st.st_mode), st.st_size))
        replace(src, dst)
    monkeypatch.setattr(os, "fdopen",
                        lambda fd, *a, **k: Spy(fdopen(fd, *a, **k)))
    monkeypatch.setattr(os, "replace", spy_replace)
    umask = os.umask(0o022)
    try:
        for mode, written in ((0o600, 0o600), (0o640, 0o600),
                              (0o644, 0o600), (None, 0o644)):
            dest = tmp_path / ("new.json" if mode is None else
                               f"mode{mode:o}.json")
            if  mode is not None:
                dest.write_bytes(b"ORIGINAL")
                dest.chmod(mode)
            modes.clear()
            cconv(data=REC + WRAP, json_file=str(dest))
            size = dest.stat().st_size
            assert modes == [("written", written, size),
                             ("renamed", mode or 0o644, size)]
            assert stat.S_IMODE(dest.stat().st_mode) == (mode or 0o644)
    finally:
        os.umask(umask)
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".tmp")]


def test_an_existing_temporary_name_is_never_touched(tmp_path, monkeypatch):
    # the temporary file is created exclusively: a file that already has
    # the chosen name keeps its bytes, and another name is tried (100 at
    # most, then "File exists")
    module = sys.modules["convertu.convertu"]
    dest, new = tmp_path / "out.json", tmp_path / "new.json"
    dest.write_bytes(b"ORIGINAL")
    taken = [tmp_path / f".{p.name}.deadbeef.tmp" for p in (dest, new)]
    for p in taken:
        p.write_bytes(b"SENTINEL")
    monkeypatch.setattr(module, "token_hex", lambda n: "deadbeef")
    for target in (dest, new):                       # every name is taken
        with pytest.raises(ConvertUError) as e:
            cconv(data=REC + WRAP, json_file=str(target))
        assert str(e.value) == f"Unable to write to {target}: " \
                               f"{os.strerror(errno.EEXIST)}"
    assert dest.read_bytes() == b"ORIGINAL"
    assert not new.exists()
    for target in (dest, new):                       # taken, then free
        names = iter(["deadbeef", "cafef00d"])
        monkeypatch.setattr(module, "token_hex", lambda n: next(names))
        assert cconv(data=REC + WRAP, json_file=str(target)) == str(target)
        assert json.loads(target.read_text(encoding="utf-8")) == REC + WRAP
    assert [p.read_bytes() for p in taken] == [b"SENTINEL"] * 2
    assert sorted(os.listdir(tmp_path)) == sorted(
        [dest.name, new.name] + [p.name for p in taken])


def test_long_destination_names(tmp_path, monkeypatch):
    # the temporary name keeps the first 50 characters of the name (whole
    # characters), so a name of 248 ASCII characters or one of 82 CJK
    # characters (246 bytes in UTF-8) is written, new and replaced
    used, replace = [], os.replace
    def spy_replace(src, dst):
        used.append(os.path.basename(src))
        replace(src, dst)
    monkeypatch.setattr(os, "replace", spy_replace)
    for name in ("a" * 248, "漢" * 82):
        dest = tmp_path / name
        for _ in range(2):                           # new, then replaced
            assert cconv(data=REC + WRAP, json_file=str(dest)) == str(dest)
            assert json.loads(dest.read_text(encoding="utf-8")) == REC + WRAP
            assert re.fullmatch(rf"\.{re.escape(name[:50])}\.[0-9a-f]{{8}}"
                                r"\.tmp", used[-1])
            assert len(used[-1].encode("utf-8")) <= 255
    assert len(used) == 4
    assert sorted(os.listdir(tmp_path)) == sorted(["a" * 248, "漢" * 82])


@pytest.mark.skipif(not os.path.exists("/dev/stdout"),
                    reason="no /dev/stdout")
def test_standard_output_is_written_directly(tmp_path):
    # /dev/stdout is in /dev, so it is written directly, not followed (on
    # Linux, its link /proc/self/fd/1 names a pipe as pipe:[N] or names a
    # redirected file, which a rename would replace; on macOS, /dev/fd/1 is
    # a regular file when the output goes to a file): to a file, which is
    # written in place (the same inode), to a pipe, and through a link
    reference = tmp_path / "reference.json"
    cconv(data=REC + WRAP, json_file=str(reference))
    expected, dests = reference.read_bytes(), ["/dev/stdout"]
    try:
        os.symlink("/dev/stdout", tmp_path / "stdout_link")
        dests.append(str(tmp_path / "stdout_link"))
    except (OSError, NotImplementedError):
        pass
    code = ("import sys\nfrom convertu import cconv\n"
            f"cconv(data={REC + WRAP!r}, json_file=sys.argv[1])\n")
    out = tmp_path / "out.txt"
    out.write_bytes(b"")
    inode = out.stat().st_ino
    for dest in dests:
        with open(out, "wb") as f:                   # to a file
            run = subprocess.run([sys.executable, "-c", code, dest],
                                 stdout=f, stderr=subprocess.PIPE, cwd=ROOT)
        assert run.returncode == 0, run.stderr.decode()
        assert out.read_bytes() == expected
        assert out.stat().st_ino == inode            # not replaced
        run = subprocess.run([sys.executable, "-c", code, dest],
                             capture_output=True, cwd=ROOT)   # to a pipe
        assert run.returncode == 0, run.stderr.decode()
        assert run.stdout == expected
    assert sorted(os.listdir(tmp_path)) == sorted(
        ["out.txt", "reference.json"] + [os.path.basename(d)
                                         for d in dests[1:]])


def test_a_link_in_a_device_folder_is_not_followed(tmp_path, monkeypatch):
    # a link in a folder whose real path is under /dev/ or /proc/ is not
    # followed but opened as it is: the folder `fd` pretends to resolve to
    # /proc/self/fd, as on Linux, where the link /proc/self/fd/1 names a
    # redirected file; that file is written in place (the same inode), with
    # no readlink of `fd/1`, no temporary file, and no rename, also when a
    # link of the user leads to `fd/1`
    fdir, victim = tmp_path / "fd", tmp_path / "out.txt"
    fdir.mkdir()
    victim.write_bytes(b"ORIGINAL")
    try:
        os.symlink(str(victim), fdir / "1")
        os.symlink("fd/1", tmp_path / "link")
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created here")
    inode, read = victim.stat().st_ino, []
    realpath, readlink, real_fdir = os.path.realpath, os.readlink, \
                                    os.path.realpath(fdir)
    def proc_realpath(p, *a, **k):                   # fd -> /proc/self/fd
        r = realpath(p, *a, **k)
        return "/proc/self/fd" if r == real_fdir else r
    def spy_readlink(p, *a, **k):
        read.append(os.path.basename(p))
        return readlink(p, *a, **k)
    def no_rename(src, dst):
        raise AssertionError(f"renamed {src}")
    monkeypatch.setattr(os.path, "realpath", proc_realpath)
    monkeypatch.setattr(os, "readlink", spy_readlink)
    monkeypatch.setattr(os, "replace", no_rename)
    for dest in (fdir / "1", tmp_path / "link"):
        victim.write_bytes(b"ORIGINAL")
        assert cconv(data=REC + WRAP, json_file=str(dest)) == str(dest)
        assert json.loads(victim.read_text(encoding="utf-8")) == REC + WRAP
        assert victim.stat().st_ino == inode
    assert read == ["link"]                          # only the user's link
    assert sorted(os.listdir(tmp_path)) == ["fd", "link", "out.txt"]
    monkeypatch.undo()                               # an ordinary folder:
    cconv(data=REC + WRAP, json_file=str(fdir / "1"))   # followed, replaced
    assert json.loads(victim.read_text(encoding="utf-8")) == REC + WRAP
    assert victim.stat().st_ino != inode and (fdir / "1").is_symlink()


@pytest.mark.skipif(not os.path.isdir("/dev"), reason="no /dev")
def test_dev_dotdot_path_gets_a_temporary_file(tmp_path, monkeypatch):
    # `/dev/../<folder>/x.json` is written like any file (its folder
    # `/dev/../<folder>` is <folder>, not under /dev): through a temporary
    # file in that folder, so a failed rename leaves an existing file
    # unchanged and creates no new one; /dev/null and a link to it are
    # still written directly
    renamed, replace = [], os.replace
    def spy_replace(src, dst):
        renamed.append(os.path.realpath(os.path.dirname(src)))
        replace(src, dst)
    monkeypatch.setattr(os, "replace", spy_replace)
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    via_dev = {p: "/dev/.." + str(p) for p in (old, new)}
    old.write_bytes(b"ORIGINAL")
    for p in (old, new):
        assert cconv(data=REC + WRAP, json_file=via_dev[p]) == via_dev[p]
        assert json.loads(p.read_text(encoding="utf-8")) == REC + WRAP
    assert renamed == [os.path.realpath(tmp_path)] * 2
    def fail(src, dst):                              # the rename fails
        raise OSError(errno.EIO, os.strerror(errno.EIO))
    monkeypatch.setattr(os, "replace", fail)
    old.write_bytes(b"ORIGINAL")
    new.unlink()
    for p in (old, new):
        with pytest.raises(ConvertUError) as e:
            cconv(data=REC + WRAP, json_file=via_dev[p])
        assert str(e.value) == f"Unable to write to {via_dev[p]}: " \
                               f"{os.strerror(errno.EIO)}"
    assert old.read_bytes() == b"ORIGINAL"
    assert sorted(os.listdir(tmp_path)) == ["old.json"]   # no temporary file
    dests = ["/dev/null"]
    try:
        os.symlink("/dev/null", tmp_path / "null")
        dests.append(str(tmp_path / "null"))
    except (OSError, NotImplementedError):
        pass
    for dest in dests:                               # the rename still fails
        assert cconv(data=REC + WRAP, json_file=dest) == dest
    assert sorted(os.listdir(tmp_path)) == sorted(
        ["old.json"] + [os.path.basename(d) for d in dests[1:]])


def test_writer_leaves_out_elements_that_are_not_objects(tmp_path):
    out = tmp_path / "out.json"
    cconv(data=[7, {"regex": "a", "x": "A"}, {"metadata": {"x": "label"}},
                {"sources": ["s"]}], json_file=str(out))
    assert json.loads(out.read_text(encoding="utf-8")) == \
           [{"regex": "a", "x": "A"}, {"metadata": {"x": "label"}},
            {"sources": ["s"]}]
    junk = [7, "s", None, True, 1.5, [1, {"regex": "a"}], []]
    shape_a = junk[:3] + REC + junk[3:5] + [{"metadata": MD}] + junk[5:] + \
              [{"sources": SRC[0]}]                  # one string, too
    cconv(data=shape_a, json_file=str(out))
    assert json.loads(out.read_text(encoding="utf-8")) == \
           REC + [{"metadata": MD}, {"sources": SRC}]
    shape_b = {"records": junk[:3] + REC + junk[3:], "metadata": MD,
               "sources": SRC}
    cconv(data=shape_b, json_file=str(out))
    assert json.loads(out.read_text(encoding="utf-8")) == \
           REC + [{"metadata": MD}, {"sources": SRC}]
    assert cconv(json_file=str(out), to="code", text="x") == "X"
    for x in (shape_a, shape_b):                     # ignored elsewhere
        assert cconv(data=x, dump=True) == REC
        assert cconv(data=x, to="code", text="x") == "X"


def test_info_returns_a_single_source_as_a_list(tmp_path):
    shape_b = {"records": REC, "metadata": MD, "sources": "src"}
    shape_a = REC + [{"metadata": MD}, {"sources": "src"}]
    out = tmp_path / "one.json"
    cconv(data=shape_b, json_file=str(out))
    from_file = cconv(json_file=str(out), info=True)
    assert from_file == [{"metadata": MD}, {"sources": ["src"]}]
    for x in (shape_b, shape_a):
        info = cconv(data=x, info=True)
        assert info == from_file and type(info[1]["sources"]) is list


def test_to_text_and_flags():
    for to in ("", None, 1, ["iso3"]):
        with pytest.raises(ConvertUError,
                           match="`to` must be a non-empty string"):
            cconv(to=to, text="Czechia")
    assert cconv(to="iso3", text=["Czechia", None, ""]) == ["CZE", None, ""]
    for text in ({"a": 1}, ["Czechia", 1], 1):
        with pytest.raises(ConvertUError, match="`text` must be a string"):
            cconv(to="iso3", text=text)
    assert cconv(info=1) == cconv(info=True)
    assert cconv(dump=0, to="iso3", text="CZ") == "CZE"
    for name in ("info", "dump"):
        with pytest.raises(ConvertUError,
                           match=f"`{name}` must be true or false"):
            cconv(**{name: "yes"})


def test_dotted_initials_and_ordered_matches():
    cities = [
        {"regex": "^(?-i:İ)stanbul$", "label": "dotted"},
        {"regex": "^istanbul$", "label": "other"},
        {"metadata": {"label": "Initial"}},
        {"sources": ["Example"]},
    ]
    names = ["İstanbul", "Istanbul", "istanbul", "ıstanbul", "I\u0307stanbul"]
    assert cconv(data=cities, to="label", text=names) == [
        "dotted", "other", "other", "other", "dotted"
    ]
    assert cconv(to="iso3", text=["Guinea-Bİssau", "Guinea", "İstanbul"]) == [
        "GNB", "GIN", "İstanbul"
    ]


def test_long_names_get_their_own_codes():
    names = {
        "Mauritania, Islamic Republic of":
            "MRT",
        "Palau, Republic of":
            "PLW",
        "Nauru, Republic of":
            "NRU",
        "Equatorial Guinea, Republic of":
            "GNQ",
        "Liechtenstein, Principality of":
            "LIE",
        "Aruba, Kingdom of the Netherlands":
            "ABW",
        "Sub-Saharan Africa (excluding high income)":
            "Sub-Saharan Africa (excluding high income)",
        "Western Sahara":
            "ESH",
        "Z\u00e1padn\u00ed Sahara":
            "ESH",
        "Litva":
            "LTU",
        "Austr\u00e1lie":
            "AUS",
        "Utd. Kingdom":
            "GBR",
        "Guinea Bissau":
            "GNB",
        "Kingdom of the Netherlands":
            "NLD",
        "Saudi Arabia, Kingdom of":
            "SAU",
        "Litauen":
            "LTU",
        "Austr\u00e0lia":
            "AUS",
        "Sahara Zachodnia":
            "ESH",
        "Ukingo wa Magharibi na Ukanda wa Gaza wa Palestina":
            "PSE",
    }
    assert cconv(to="iso3", text=list(names)) == list(names.values())
    for s in list(names)[:6]:                          # one record only
        assert sum(re.search(r["regex"], s, re.I) is not None
                   for r in RECORDS) == 1
