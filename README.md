# pyconvertu — From/to Classification Converter

**pyconvertu** converts text into a target classification with a JSON mapping of regular expressions: e.g., country names in English, French, Spanish, Russian, Czech, Arabic, or Chinese and ISO 3166-1 alpha-2, alpha-3, or numeric codes into any of these names or codes. It can also return the mapping and its metadata, validate a classification, and write a classification of your own to a JSON file. The package is imported as `convertu` and has a command-line interface, `cconv`.

Every input is matched in Unicode normalization form C (NFC) and without leading or trailing whitespace; the first record whose regular expression matches wins, and an input that matches nothing is returned unchanged (see [How Matching Works](#how-matching-works) and [Limitations](#limitations)).

Version 1.3.0 of pyconvertu corresponds to version 1.3.0 of the R package [rconvertu](https://github.com/econcz/rconvertu), version 1.1.0 of the Julia package `ConvertU.jl`, version 1.2.0 of the MATLAB package `mconvertu`, and Stata's [`pyconvertu`](https://github.com/econcz/stata-pyconvertu) 1.5.0 and [`cconv`](https://github.com/econcz/stata-cconv) 1.2.0: all six share the bundled classifications and give the same results on their codes and on their names in seven languages (see [Correspondence with Other Versions](#correspondence-with-other-versions)). Changes between versions are listed in [CHANGELOG.md](https://github.com/econcz/pyconvertu/blob/main/CHANGELOG.md).

## Contents

- [Installation](#installation)
- [Quick Start](#quick-start)
- [How Matching Works](#how-matching-works): [In Plain Terms](#in-plain-terms), [The Bundled Classification](#the-bundled-classification), [The Classification Format](#the-classification-format)
- [Examples](#examples):
  [1. Names and Codes](#1-names-and-codes-to-iso-3166-1-codes),
  [2. Names in Seven Languages](#2-names-in-seven-languages),
  [3. Accents, Padding, and Unmatched Text](#3-accents-padding-and-unmatched-text),
  [4. Metadata and Records](#4-metadata-and-records-info-and-dump),
  [5. A Classification of Your Own](#5-a-classification-of-your-own-data),
  [6. Writing and Reading a File](#6-writing-and-reading-a-classification-file-json_file),
  [7. Validation](#7-validating-a-classification-check_classification),
  [8. Command Line](#8-the-command-line-interface-cconv)
- [User Reference](#user-reference): [`cconv`](#conversion-cconv-and-convertu), [`check_classification`](#validation-check_classification), [`ConvertUError`](#errors-convertuerror), [the command line](#command-line-cconv)
- [Warnings and Troubleshooting](#warnings-and-troubleshooting)
- [Limitations](#limitations)
- [Correspondence with Other Versions](#correspondence-with-other-versions)
- [What's New in 1.3.0](#whats-new-in-130)
- [Citing](#citing)
- [Acknowledgments](#acknowledgments) · [License](#license)

## Installation

```bash
python -m pip install git+https://github.com/econcz/pyconvertu.git@v1.3.0
```

Alternatively, run `conda install -c ilyabolotov pyconvertu=1.3.0`. The version on PyPI may differ from this GitHub release.

The package requires Python ≥ 3.10 and has no dependencies; the examples below were run with Python 3.12. It installs the module `convertu` and the command `cconv`.

The tests and the docstring examples run with pytest from a copy of the repository (they were run with Python 3.12 on macOS arm64):

```bash
python -m pytest --doctest-modules convertu tests
```

## Quick Start

The example converts two country names into ISO 3166-1 alpha-3 codes and a padded name into the French short name.

```python
from convertu import cconv

# a list gives a list, a string gives a string
print(cconv(to="iso3", text=["Czech Republic", "Slovakia"]))
print(cconv(to="name_fr", text="  Afghanistan "))
```

Output:

```text
['CZE', 'SVK']
Afghanistan (l')
```

`to` names the field to return, here the alpha-3 code (`iso3`) and the French short name (`name_fr`) of the bundled ISO 3166-1 classification. The padding of `"  Afghanistan "` is removed before matching; an input that matches no record would be returned unchanged.

When reading the output, look first at:

- **unconverted inputs**, i.e., values that are not valid codes of the target field: they matched no record, or a record whose value in the target field is `null` ([Example 3](#3-accents-padding-and-unmatched-text)); for an exact audit, convert into a field that has a distinct, non-null value in every record, such as `iso3`;
- **empty values**: the field is empty in the matched record (the numeric code of Kosovo, [Example 1](#1-names-and-codes-to-iso-3166-1-codes)).

## How Matching Works

### In Plain Terms

`cconv()` converts each input string in four steps:

1. **Clean copy.** The input is put into Unicode normalization form C (NFC) and stripped of leading and trailing whitespace: the characters `str.strip()` removes (U+0009–U+000D, U+001C–U+0020, U+0085, U+00A0, U+1680, U+2000–U+200A, U+2028, U+2029, U+202F, U+205F, U+3000). Decomposed accents (`e` followed by U+0301) and padding therefore give the same result as the composed, trimmed text.
2. **Patterns.** Every record with a non-empty `regex` and the field `to` is compiled once, case-insensitively (`re.I`) and without a multiline flag, so `^` and `$` anchor the whole input. A pattern that does not compile is skipped.
3. **First match wins.** The records are tried in the order of the file; the value of the field `to` of the first record whose pattern matches is returned (the input itself if that value is `null`).
4. **Unmatched input.** An input that matches nothing is returned unchanged, not normalized or trimmed.

Three properties matter most in practice:

- **The order of the records matters.** The first matching record wins, so a broad pattern placed early takes the inputs of the records after it. In the bundled classification, every code and every name in the seven languages matches exactly one record, also decomposed and padded.
- **Unmatched text passes through.** The output can mix converted values and unconverted inputs; compare it with the values of the field (e.g., from `dump`) to find the inputs that were not converted ([Example 3](#3-accents-padding-and-unmatched-text)).
- **The patterns are Python `re` patterns** in every version: R and Julia run them with PCRE2 (rconvertu always sets `perl = TRUE`, so nothing has to be switched on), Stata's `cconv` with ICU, and MATLAB after a translation. A classification meant for all versions should use the portable subset described in [The Classification Format](#the-classification-format).

### The Bundled Classification

`convertu/classification.json` is the ISO 3166-1 list of countries and territories (250 records), the same file as the default classification of the R, Julia, MATLAB, and Stata versions:

| Field | Content | Recognized as input |
|---|---|---|
| `iso2` | alpha-2 code, e.g., `"AF"` | yes |
| `iso3` | alpha-3 code, e.g., `"AFG"` | yes |
| `isoN` | numeric code, three digits as text, e.g., `"004"` (empty for Kosovo) | yes |
| `name_en` | English short name, e.g., `"Afghanistan"` | yes |
| `name_fr` | French short name, e.g., `"Afghanistan (l')"` | yes |
| `name_es` | Spanish short name, e.g., `"Afganistán"` | yes |
| `name_ru`, `name_cs` | Russian and Czech short names, e.g., `"Афганистан"` and `"Afghánistán"` | yes |
| `name_ar`, `name_zh` | Arabic and Chinese short names, e.g., `"أفغانستان"` and `"阿富汗"` | yes |

The regular expressions take the three codes and the names in all seven languages: English, French, Spanish, Russian, Czech, Arabic, and Chinese (with common variants such as *Ivory Coast*, *Burma*, or *Holland*). Every name field is thus recognized as input and available as output. The metadata describe the fields, and the four sources are listed by `info` ([Example 4](#4-metadata-and-records-info-and-dump)). Five ancillary classifications in the same format are in the same folder and are read with `json_file`: `iso0639-2_all.json` (ISO 639 languages, 487 records), `iso4217-2026_all.json` (ISO 4217 currencies, 182), `isogroups-un_m49.json` (regions of the United Nations M49 standard, 251), `isogroups-imf_weo.json` (country groups of the International Monetary Fund, 196), and `isogroups-eu_ea.json` (European Union and euro area, 28). Their codes and their names in the seven languages are recognized in the same way; `importlib.resources.files("convertu").joinpath("iso4217-2026_all.json")` gives the path of one.

### The Classification Format

A classification is a JSON array of records, each with a `regex` and any other fields, followed by one `metadata` object (descriptions of the fields) and one `sources` array:

```json
[
  {
    "regex": "^(.*afgh.*|\\s*AFG\\s*|\\s*AF\\s*|\\s*004\\s*)$",
    "iso2": "AF",
    "iso3": "AFG",
    "isoN": "004",
    "name_en": "Afghanistan",
    "name_fr": "Afghanistan (l')"
  },
  {
    "metadata": {
      "iso3": "ISO 3166-1 alpha-3 code",
      "name_en": "English short name"
    }
  },
  {
    "sources": [
      "[https://www.iso.org/obp/ui/#search](ISO 3166-1)"
    ]
  }
]
```

- **Records.** Only `regex` has a meaning; the other fields are the classifications to convert into. A record without the field `to` is skipped for that conversion.
- **Metadata and sources.** Exactly one of each; `check_classification()` checks the structure ([Example 7](#7-validating-a-classification-check_classification)), and `cconv(data=...)` applies the same checks. A record cannot have a `metadata` or `sources` key: in the list layout, such an element is the wrapper, and in the dictionary layout, such a record is rejected.
- **Files.** A classification file is UTF-8 text: a file that is not valid UTF-8 raises `ConvertUError`, and so does a file with `NaN`, `Infinity`, or `-Infinity`, which are not JSON. A key repeated in a record keeps its last value.
- **Portable patterns.** For a file that works alike in all versions, write the characters themselves (a literal `é`, `č`, `я`, or `中`) rather than `\xe9`, `\u00e9`, or `\N{...}` escapes (PCRE has no `\u`), `[0-9]` rather than `\d`, and a written-out class such as `[^a-z0-9_À-ɏͰ-ӿḀ-ỿ]` rather than `\W` or `\b`, as in the bundled files; look-aheads such as `(?!...)` work in every version (in R through PCRE2, which rconvertu always uses), and the bundled patterns stay within 2,045 bytes. Even this subset leaves differences: the engines disagree on special case folds (ICU matches `ß` with `ss` and the ligature U+FB06 with `st`), so test unusual input in each version you use.

`cconv(data=..., json_file=...)` writes the file as `json.dumps(..., ensure_ascii=False, indent=2)` formats it (UTF-8, LF line breaks), which escapes quotes and backslashes itself, so a regular expression needs no extra escaping ([Example 6](#6-writing-and-reading-a-classification-file-json_file)). Elements that are not objects (dictionaries) are left out of the file. Only the built-in JSON types can be written: `dict`, `list` (a `tuple` is written as a list), `str`, `int`, `float`, `bool`, and `None`, with their subclasses (e.g., `numpy.float64`). The complete text is built first, so a value that cannot be written as JSON (e.g., a set, a NumPy number such as `numpy.int64`, `NaN`, `Infinity`, or a complex number) raises `ConvertUError` before anything is written. The text is then written to a temporary file in the same folder (`.<name>.<random>.tmp`), which is renamed over the destination (`os.replace()`), so a failed write (e.g., on a full disk) leaves an existing file unchanged and no temporary file behind. A symbolic link is written through (the file it points to is replaced, and the link stays a link). It is followed one link at a time, up to 40 links, with its text as written: an absolute text replaces the path, a relative one is joined to the folder of the link, and `..` and a final `/` are left for the operating system to resolve. So a link that the operating system cannot follow (e.g., `absent/../victim` with no folder `absent`, or `victim/` with `victim` a file) is refused and changes nothing, as is a destination with a final `/`. An existing file that cannot be written (e.g., mode 444) is refused; the folder must be writable, since the temporary file is created there; and an existing file keeps its permission bits. A path in a folder whose real path is under `/dev/` or `/proc/` (e.g., `/dev/stdout`, `/dev/fd/1`, or `/proc/self/fd/1`), given or reached through a link, is not followed further and is written directly, with no temporary file and no rename, so the standard output can be written also when it goes to a file (the file is written in place, not replaced); a device or a named pipe elsewhere, which cannot be replaced, is written directly as well. `/dev/../<folder>/<file>` is in `<folder>`, not in `/dev/`, and is written through a temporary file like any other file.

## Examples

Each example below is self-contained; the output shown was produced by running it with pyconvertu 1.3.0 (Python 3.12, macOS arm64). The same examples, with the same results, are in the READMEs of rconvertu, ConvertU.jl, and mconvertu and, as Stata commands, in the help files of `pyconvertu` and `cconv`.

### 1. Names and Codes to ISO 3166-1 Codes

Names in English or French and codes of any kind are converted into two of the codes and back into the English name.

```python
from convertu import cconv

# input: names in English and French, an alpha-2 and a numeric code
text = ["Czechia", "Slovaquie", "DE", "004", "Kosovo", "Atlantis"]

# results
print(cconv(to="iso3",    text=text))
print(cconv(to="isoN",    text=text))
print(cconv(to="name_en", text=text))
```

Output:

```text
['CZE', 'SVK', 'DEU', 'AFG', 'XKX', 'Atlantis']
['203', '703', '276', '004', '', 'Atlantis']
['Czechia', 'Slovakia', 'Germany', 'Afghanistan', 'Kosovo*', 'Atlantis']
```

The numeric codes are text with three digits (`"004"`, not `4`). Kosovo has no ISO 3166-1 numeric code, so its `isoN` is empty, and its English name carries the footnote mark of the metadata (`* (Footnotes)`). *Atlantis* matches no record and is returned unchanged.

### 2. Names in Seven Languages

The names in English, French, Spanish, Russian, Czech, Arabic, and Chinese are output fields, and the regular expressions recognize all of them as input, so a name in one language converts into any other language or into a code.

```python
from convertu import cconv

# input: names in English and French
text = ["Germany", "Chine", "United States of America"]

# results
print(cconv(to="name_cs", text=text))
print(cconv(to="name_ru", text=text))
print(cconv(to="name_zh", text=text))

# Spanish, Russian, Czech, Chinese, and Arabic names as input
print(cconv(to="iso3", text=["Alemania", "Китай", "Japonsko", "法国", "مصر"]))
```

Output:

```text
['Německo', 'Čína', 'Spojené státy americké']
['Германия', 'Китай', 'Соединённые Штаты Америки']
['德国', '中华人民共和国', '美利坚合众国（美国）']
['DEU', 'CHN', 'JPN', 'FRA', 'EGY']
```

*Alemania*, *Китай*, *Japonsko*, *法国*, and *مصر* are Germany, China, Japan, France, and Egypt in Spanish, Russian, Czech, Chinese, and Arabic. A name in another language, e.g., *Deutschland*, is returned unchanged.

### 3. Accents, Padding, and Unmatched Text

The input is matched in NFC without outer whitespace; an input that matches nothing comes back exactly as it was.

```python
from convertu import cconv

# input: a decomposed accent with padding (e + U+0301, a tab), composed and
# unaccented spellings, upper case, an unknown name, and an empty string
text = ["  Re\u0301union\t", "C\u00f4te d'Ivoire", "Cote d'Ivoire",
        "CÔTE D'IVOIRE", "Atlantis", ""]

# results
print(cconv(to="iso3", text=text))
print(repr(cconv(to="iso3", text=" Atlantis ")))
```

Output:

```text
['REU', 'CIV', 'CIV', 'CIV', 'Atlantis', '']
' Atlantis '
```

The unmatched `" Atlantis "` keeps its padding: only the copy that is matched is cleaned.

### 4. Metadata and Records: `info` and `dump`

`info=True` returns the `metadata` and `sources` entries, `dump=True` the records; neither converts anything.

```python
from convertu import cconv

# metadata and sources
info = cconv(info=True)
print(list(info[0]["metadata"]))          # the described fields
print(len(info[1]["sources"]))            # the number of sources

# records
records = cconv(dump=True)
print(len(records))
afg = next(r for r in records if r["iso3"] == "AFG")
print({k: v for k, v in afg.items() if k != "regex"})
```

Output:

```text
['* (Footnotes)', 'iso2', 'iso3', 'isoN', 'name_ar', 'name_cs', 'name_en', 'name_es', 'name_fr', 'name_ru', 'name_zh']
4
250
{'iso2': 'AF', 'iso3': 'AFG', 'isoN': '004', 'name_en': 'Afghanistan', 'name_fr': "Afghanistan (l')", 'name_es': 'Afganistán', 'name_ru': 'Афганистан', 'name_cs': 'Afghánistán', 'name_ar': 'أفغانستان', 'name_zh': '阿富汗'}
```

### 5. A Classification of Your Own: `data`

A classification can be supplied directly, here a list of two records with a field `region`, the metadata, and the sources. `data` is checked like a file ([Example 7](#7-validating-a-classification-check_classification)) and may also be a dictionary with the keys `records`, `metadata`, and `sources`.

```python
from convertu import cconv

# classification
regions = [
    {"regex": "^(.*czech.*|\\s*CZE?\\s*)$", "iso3": "CZE", "region": "Europe"},
    {"regex": "^(.*afgh.*|\\s*AFG?\\s*)$",  "iso3": "AFG", "region": "Asia"},
    {"metadata": {"iso3": "ISO 3166-1 alpha-3 code", "region": "Continent"}},
    {"sources": ["[https://unstats.un.org/unsd/methodology/m49/](UN M49)"]},
]

# results
print(cconv(data=regions, to="region", text=["Czechia", "AF", "Atlantis"]))
print(cconv(data=regions, to="iso3",   text=["Czech Republic", " cz "]))
```

Output:

```text
['Europe', 'Asia', 'Atlantis']
['CZE', 'CZE']
```

The country file has no city rule. In a custom file, `^istanbul$` matches all four initials. To give `İstanbul` its own label, put the case-sensitive exception first. NFC turns `I` followed by U+0307 into `İ`, but `i` followed by U+0307 remains two characters.

```python
from convertu import cconv

cities = [
    {"regex": "^(?-i:İ)stanbul$", "label": "dotted"},
    {"regex": "^istanbul$", "label": "other"},
    {"metadata": {"label": "Initial"}},
    {"sources": ["Example"]},
]
names = ["İstanbul", "Istanbul", "istanbul", "ıstanbul"]
print(cconv(data=cities, to="label", text=names))
```

Output:

```text
['dotted', 'other', 'other', 'other']
```

### 6. Writing and Reading a Classification File: `json_file`

With both `data` and `json_file`, the classification is written to the file and its path is returned; with `json_file` alone, the file is read.

```python
import os, tempfile
from convertu import cconv

regions = [
    {"regex": "^(.*czech.*|\\s*CZE?\\s*)$", "iso3": "CZE", "region": "Europe"},
    {"regex": "^(.*afgh.*|\\s*AFG?\\s*)$",  "iso3": "AFG", "region": "Asia"},
    {"metadata": {"iso3": "ISO 3166-1 alpha-3 code", "region": "Continent"}},
    {"sources": ["[https://unstats.un.org/unsd/methodology/m49/](UN M49)"]},
]

# write
f = os.path.join(tempfile.mkdtemp(), "regions.json")
cconv(data=regions, json_file=f)

# read
print(cconv(json_file=f, to="region", text=["CZE", "Afghanistan"]))
with open(f, encoding="utf-8") as fh:
    print(fh.read())
```

Output:

```text
['Europe', 'Asia']
[
  {
    "regex": "^(.*czech.*|\\s*CZE?\\s*)$",
    "iso3": "CZE",
    "region": "Europe"
  },
  {
    "regex": "^(.*afgh.*|\\s*AFG?\\s*)$",
    "iso3": "AFG",
    "region": "Asia"
  },
  {
    "metadata": {
      "iso3": "ISO 3166-1 alpha-3 code",
      "region": "Continent"
    }
  },
  {
    "sources": [
      "[https://unstats.un.org/unsd/methodology/m49/](UN M49)"
    ]
  }
]
```

rconvertu, ConvertU.jl, and mconvertu write the same bytes, and Stata's `pyconvertu __dump` writes the same layout from data in memory; the file can be read by every version.

### 7. Validating a Classification: `check_classification`

`check_classification()` accepts either the list layout of a classification file or a dictionary with the keys `records`, `metadata`, and `sources`; it raises `ConvertUError` for an invalid one. `cconv(data=...)` applies the same checks, with the same messages.

```python
from convertu import check_classification, ConvertUError

regions = [
    {"regex": "^(.*czech.*|\\s*CZE?\\s*)$", "iso3": "CZE", "region": "Europe"},
    {"regex": "^(.*afgh.*|\\s*AFG?\\s*)$",  "iso3": "AFG", "region": "Asia"},
    {"metadata": {"iso3": "ISO 3166-1 alpha-3 code", "region": "Continent"}},
    {"sources": ["[https://unstats.un.org/unsd/methodology/m49/](UN M49)"]},
]

# the list layout and the dictionary layout
print(check_classification(regions))
print(check_classification({"records":  regions[:2],
                            "metadata": regions[2]["metadata"],
                            "sources":  regions[3]["sources"]}))

# an invalid classification: no metadata
try:
    check_classification(regions[:2] + regions[3:])
except ConvertUError as e:
    print(e)
```

Output:

```text
True
True
exactly one `metadata`
```

### 8. The Command-Line Interface: `cconv`

The command `cconv` converts its arguments, or the lines of the standard input, and prints one result per line.

```bash
cconv -t iso3 'Czech Republic' Slovakia
printf 'Czech Republic\nSlovakia\n' | cconv -t name_fr
```

Output:

```text
CZE
SVK
Tchéquie (la)
Slovaquie (la)
```

## User Reference

The docstrings of the package describe every function and argument; this section summarizes them.

### Conversion: `cconv` and `convertu`

```python
cconv(data=None, json_file=None, info=False, dump=False, to="", text=None)
```

Convert text into a target classification, or return the metadata or the records of the classification. `convertu` is an alias of `cconv`, as in rconvertu, ConvertU.jl, and mconvertu: `convertu(...)` calls `cconv(...)` (the name is the submodule `convertu.convertu`, made callable, so `import convertu.convertu` still gives the module).

**Parameters:**

`data` : *list[dict]* | *dict*, optional<br>
A classification supplied directly, in either shape that `check_classification()` accepts and checked with its rules: the layout of a classification file (records, one `metadata`, and one `sources` entry) or a dictionary with the keys `records`, `metadata`, and `sources` (a single string in `sources` becomes a list). A record cannot have a `metadata` or `sources` key, and elements that are not objects (dictionaries) are ignored. Without `json_file`, it is used for the conversion; with `json_file`, it is written to that file in the layout of a classification file, without the elements that are not objects, and the path of the file is returned. Only the built-in JSON types can be written ([The Classification Format](#the-classification-format)): a value of another type (e.g., a NumPy number such as `numpy.int64`), `NaN`, `Infinity`, or a complex number raises `ConvertUError` before anything is written. The file is written through a temporary file in the same folder, which is then renamed over it, so a failed write leaves an existing file unchanged; a symbolic link is written through, a read-only file is refused, and an existing file keeps its permission bits.

`json_file` : *str*, optional<br>
Path of a classification JSON file in UTF-8 (a leading `~` is the home folder); the bundled `classification.json` by default (five ancillary classifications are in the same folder, see [The Bundled Classification](#the-bundled-classification)). Read when `data` is not supplied; a key repeated in a record keeps its last value, and `NaN`, `Infinity`, and `-Infinity`, which are not JSON, raise `ConvertUError`.

`info` : *bool*, default = *False*<br>
Return the `metadata` and `sources` entries. No conversion. `True`, `False`, `1`, and `0` are accepted.

`dump` : *bool*, default = *False*<br>
Return the records (without the `metadata` and `sources` entries). No conversion. `True`, `False`, `1`, and `0` are accepted.

`to` : *str*<br>
The field to return from the matched record, e.g., `"iso3"`: a non-empty string, required unless `info` or `dump` is set, or `data` is written to `json_file`. Records without this field are skipped; if no record has it, the text is returned unchanged.

`text` : *str* | *list[str]* | *None*<br>
The text to convert: a string gives one value, a list gives a list of the same length, `None` gives `[]`. A `None` in the list stays `None`.

**Returns:** with `info=True` or `dump=True`, a list of dictionaries; with `data` and `json_file`, the path of the written file (`json_file` with a leading `~` expanded); otherwise one value for a string `text` and a list for a list. Each value is the field `to` of the matched record as stored: a string in the bundled classification; a number, boolean, list, or dictionary where a custom classification has one (hence the return annotation `Any`). A JSON `null`, or no match, returns the input unchanged.

### Validation: `check_classification`

```python
check_classification(x)
```

Validate a classification, e.g., one read with `json.load()`, as `check_classification()` does in rconvertu, ConvertU.jl, and mconvertu. Two shapes are accepted:

- a list of records with one `metadata` and one `sources` entry (the layout of a classification file);
- a dictionary with the keys `records`, `metadata`, and `sources`.

`metadata` must be a non-empty dictionary, `sources` a non-empty list of strings (or a single string), `records` a non-empty list, and at least one record must have a non-empty `regex`; no other keys are enforced. A record cannot have a `metadata` or `sources` key (in the list layout, an element with such a key is the `metadata` or `sources` entry). Elements that are not objects (dictionaries) are ignored, and `cconv()` leaves them out of a written file. Returns `True` or raises `ConvertUError`.

This is a structural check: it does not test that the patterns compile, that every record can be reached, that an input matches only one record, or that the values can be written as JSON (a `NaN` or a complex number, for one, cannot be). [Inputs That Match Several Records](#inputs-that-match-several-records) shows how to list every record an input matches. A file read with `json_file` is checked only for being a JSON array, not with these rules.

### Errors: `ConvertUError`

```python
ConvertUError(message="An error occurred in convertu", code=None)
```

The exception raised for invalid inputs, for classification files that cannot be found, read, or parsed (including files that are not valid UTF-8 or contain `NaN` or `Infinity`), and for classifications that cannot be written (including values that cannot be written as JSON), with the attributes `message` and `code`; `as_dict()` returns `{"error": message, "code": code}`. It is the counterpart of `ConvertUError` in ConvertU.jl, of the condition class `convertuError` in rconvertu, and of the error identifier `convertu:error` in mconvertu.

### Command Line: `cconv`

```text
cconv [-h] [-v] [-s PATH] [-t FIELD] [--info] [--dump] [text ...]
```

| Option | Meaning |
|---|---|
| `-t`, `--to FIELD` | the field to return, e.g., `iso3` (required unless `--info` or `--dump`) |
| `-s`, `--source PATH` | path of a classification JSON file (the bundled file by default) |
| `--info`, `--dump` | print the metadata and sources or the records as JSON; `--info` takes precedence over `--dump` |
| `text` | the inputs; without them, the lines of the standard input |
| `-v`, `--version` | print the version |

One result is printed per input, each on its own line, and an input that matches nothing is printed unchanged, padding included. Without arguments, every line of the standard input is one input: only its line break (a line feed, or a carriage return and a line feed) is removed, so blank and whitespace-only lines are kept and the output lines align with the input lines. An empty argument (`''`) is an input too and gives an empty line. The exit statuses and messages are listed under [Exit Statuses of the Command Line](#exit-statuses-of-the-command-line).

```bash
printf 'AF\n\nAtlantis\nCZ\n' | cconv -t iso3
```

Output:

```text
AFG

Atlantis
CZE
```

## Warnings and Troubleshooting

pyconvertu issues no warnings: an input that matches nothing is not an error and is returned unchanged, and a record whose `regex` does not compile is skipped without notice. Invalid inputs and unusable files raise `ConvertUError` in Python; the command `cconv` reports them on the standard error and exits with status 1.

### Inputs That Match Several Records

`cconv()` returns the first match only, and neither a conversion nor `check_classification()` shows whether an input matches one record alone. To list every record that an input matches, apply the patterns as `cconv()` does:

```python
import re, unicodedata
from convertu import cconv

# every record whose pattern matches the cleaned input, in file order
def matches(s, to="iso3"):
    t = unicodedata.normalize("NFC", s).strip()
    return [r[to] for r in cconv(dump=True)
            if to in r and r.get("regex") and re.search(r["regex"], t, re.I)]

print(cconv(to="iso3", text="Turkme"))
print(matches("Turkme"))
```

Output:

```text
TUR
['TUR', 'TKM']
```

*Turkme*, the beginning of *Turkmenistan*, also matches the earlier pattern for *Türkiye*, which wins.

### Library Errors (`ConvertUError`)

| Message | Cause and remedy |
|---|---|
| \`data\` must be a list or a dict / a dict \`data\` needs the keys \`records\`, \`metadata\`, and \`sources\` | `data` (or the argument of `check_classification()`) is neither of the two accepted shapes ([The Classification Format](#the-classification-format)), or a dictionary lacks one of the three keys. |
| exactly one \`metadata\` / exactly one \`sources\` | The list has no or several `metadata` or `sources` entries. |
| \`metadata\` must be a non-empty dict / \`sources\` must be a non-empty list of strings | The metadata is empty or not a dictionary, or the sources are empty or not strings (a single string is accepted). |
| need at least one record / at least one record needs non-empty \`regex\` | The classification has no records, or no record has a pattern. |
| a record cannot have a \`metadata\` or \`sources\` key | A record of the dictionary shape has a `metadata` or `sources` key, which would make it a wrapper in the list shape. |
| Classification file not found: … / Unable to read …: … / Invalid JSON in …: … | `json_file` does not exist, cannot be read, is not valid JSON, is not valid UTF-8, or contains `NaN` or `Infinity` (e.g., *Invalid JSON in …: NaN is not valid JSON*). |
| Mapping JSON must be a list of objects | The file is valid JSON but not an array (e.g., a single record). |
| Unable to write to …: … | The file of `cconv(data=..., json_file=...)` cannot be written: e.g., its folder does not exist or cannot be written (the temporary file is created there), the file is read-only (*Unable to write to …: Permission denied*), a symbolic link leads to a path that the operating system cannot follow (e.g., *Unable to write to …: No such file or directory* or *Not a directory*) or through more than 40 links (*Unable to write to …: Too many levels of symbolic links*), or the disk is full. Or a value cannot be written as JSON: `NaN` or `Infinity`, i.e., a float that is not finite (*Unable to write to …: NaN and Infinity are not valid JSON*); a complex number, also one with a NaN part (*Unable to write to …: complex numbers are not valid JSON*); an object of a type other than the built-in JSON types (`dict`, `list`, `tuple`, `str`, `int`, `float`, `bool`, `None`, and their subclasses), e.g., a set or a NumPy number such as `numpy.float32` or `numpy.int64`, which gives Python's message (*Unable to write to …: Object of type float32 is not JSON serializable*); a circular reference; or a string with an unpaired surrogate. A failed write leaves an existing file unchanged: nothing is written until the complete text was built, and the text goes to a temporary file in the same folder, which is renamed over the file (a symbolic link is written through) or removed if anything fails. |
| \`to\` must be a non-empty string | A conversion was requested without a field, e.g., `to=""` or `to=None`. |
| \`text\` must be a string, a list of strings, or None | `text` is of another type, e.g., a tuple, a number, or a list with a number. |
| \`info\` must be true or false / \`dump\` must be true or false | The flag is not `True`, `False`, `1`, or `0`. |

### Encoding Errors

Classification files are read and written as UTF-8. A file that is not valid UTF-8 raises `ConvertUError` (*Invalid JSON in …: not valid UTF-8*), not Python's `UnicodeDecodeError`. A string that UTF-8 cannot encode, i.e., an unpaired surrogate such as `"\ud800"` (which a JSON file can contain as an escape), raises `ConvertUError` (*Unable to write to …: …*) when it is to be written, before anything is written. The command `cconv` reads the standard input in the encoding Python uses for it (UTF-8 on most systems) and writes UTF-8; text that cannot be decoded or encoded ends the command with *error: the standard input cannot be decoded as …: …* or *error: the output cannot be encoded as …: …*.

### Exit Statuses of the Command Line

The command `cconv` prints no traceback: an error ends it with one line on the standard error, `error:` followed by the message (status 1), or with the usage line and the message of `argparse` (status 2).

| Exit status | Meaning |
|---|---|
| 0 | Success. |
| 1 | *error: --to/-t is required unless using --info or --dump*, *error: provide at least one input text (args or STDIN)*, the message of a `ConvertUError` (e.g., *error: Classification file not found: …* for a `--source` that does not exist), or an encoding error (above). |
| 2 | Invalid options or arguments, reported by `argparse` with the usage line (e.g., *unrecognized arguments*). |
| 130 | Interrupted (Ctrl+C). |

## Limitations

- **Patterns, not a dictionary.** The conversion is as good as the regular expressions: a misspelling or a variant they do not cover is returned unchanged, and an ambiguous name goes to the record that takes it (*Korea* gives `KOR`, *Congo* gives `COG`). There is no fuzzy matching and no transliteration (*Chekhiya* is returned unchanged).
- **Current countries only.** The bundled classification is the current ISO 3166-1 list. Names of former countries are returned unchanged (*Czechoslovakia*, *Yugoslavia*, *USSR*) or matched to a current country where a pattern takes them (*East Germany* gives `DEU`); check historical data before converting it.
- **Seven languages.** Names are recognized in English, French, Spanish, Russian, Czech, Arabic, and Chinese ([Example 2](#2-names-in-seven-languages)); a name in another language is returned unchanged unless a pattern takes its spelling (*Litauen* gives `LTU`, *Deutschland* is returned unchanged).
- **Normalization.** Only NFC and outer whitespace are normalized; inner whitespace, punctuation, and compatibility forms (e.g., full-width letters) are left to the patterns.
- **Replaced, not rewritten.** `cconv(data=..., json_file=...)` replaces an existing file with a new one and keeps only its permission bits: a hard link to the old file keeps the old text, and the owner, access-control lists, and extended attributes are those of a new file written by the user.
- **Regular-expression dialects.** The same pattern can behave differently in Python's `re`, PCRE2 (R, Julia), ICU (Stata's `cconv`), and MATLAB's `regexp`, e.g., `\b`, `\u` escapes, word characters, or special case folds; the portable subset of [The Classification Format](#the-classification-format) avoids most of these differences.

## Correspondence with Other Versions

| Feature | Python (pyconvertu 1.3.0) | R (rconvertu 1.3.0) | Julia (ConvertU.jl 1.1.0) | MATLAB (mconvertu 1.2.0) | Stata (`pyconvertu` 1.5.0 / `cconv` 1.2.0) |
|---|---|---|---|---|---|
| convert | `cconv(to=, text=)` | `cconv(to =, text =)` | `cconv(to =, text =)` | `convertu.cconv('to', …, 'text', …)` | `pyconvertu var, to() generate()` / `replace` / `print` (`cconv` alike) |
| metadata and sources | `info=True` | `info = TRUE` | `info = true` | `'info', true` | `__info` |
| records | `dump=True` | `dump = TRUE` | `dump = true` | `'dump', true` | `__classification, to()` (the values of one field) |
| another classification | `json_file`, `data` | `json_file`, `data` | `json_file`, `data` | `'json_file'`, `'data'` | `from()` |
| write a classification | `data` + `json_file` | `data` + `json_file` | `data` + `json_file` | `'data'` + `'json_file'` | `pyconvertu __dump, to()` (from data in memory; `cconv __dump` only displays the records) |
| validate | `check_classification()` | `check_classification()` | `check_classification()` | `convertu.check_classification()` | — |
| errors | `ConvertUError` | `convertuError` (condition) | `ConvertUError` | `convertu:error` | Stata errors (e.g., 198, 7102) |
| regex engine | Python `re` | PCRE2 (`perl = TRUE`, always on) | PCRE2 | MATLAB `regexp` (translated) | Python `re` / ICU |

All versions match the NFC form of the input without outer whitespace, case-insensitively, and without a multiline flag; they take the first matching record (a zero-width match counts) and return unmatched text unchanged. They give the same results on every code and every name in the seven languages of the bundled classification and of the five ancillary ones, converted into each of their fields, in NFC, NFD, and padded form, and on unmatched text; other inputs and classifications can meet the dialect differences listed under Limitations. The five ancillary classifications (languages, currencies, and three sets of country groups) are shipped with every version and are read with `json_file`. The Python, R, Julia, and MATLAB versions also share the rules for `data` (those of `check_classification()`, with the same messages up to the name of the type), for files (UTF-8 only; `NaN` and `Infinity`, which are not JSON, are refused when reading and writing; a key repeated in a record keeps its last value; elements that are not objects are left out of a written file; a failed write leaves an existing file unchanged), for `to` (a non-empty string), and for missing values in `text` (kept), and their writers reproduce the bundled classification files byte for byte. In Stata, an empty string is the missing value of a string variable, and both commands leave it unchanged. They differ in how numbers are kept: pyconvertu and mconvertu return a field value as stored (a JSON number as a number), rconvertu and ConvertU.jl as text, and the writers may spell the same number differently (e.g., `1e-08` in Python, `1.0e-8` in Julia).

## What's New in 1.3.0

The bundled classification is the updated ISO 3166-1 list with names in seven languages: English, French, Spanish, Russian, Czech, Arabic, and Chinese. Spanish (`name_es`) and Arabic (`name_ar`) are new fields, and the regular expressions now recognize the names in all seven languages, not only the English and French ones: *Alemania*, *Германия*, *Německo*, *ألمانيا*, and *德国* all give `DEU`. The codes are the same, and every English and French name of version 1.2.4 still gives its own record. Some names follow the current sources (e.g., *Česko* is the Czech name of Czechia), and the file lists four sources.

The patterns use one syntax for all versions: literal characters instead of escapes, `[0-9]`, a written-out class instead of `\W`, and look-aheads that keep names of rivers, gulfs, lakes, and cities from matching (*Niger River* and *Mexico City* are returned unchanged). They give the same results in Python's `re`, in PCRE2 (R, where `perl = TRUE` is always on, and Julia), in MATLAB and GNU Octave, and in Stata. Five ancillary classifications in the same format are shipped with the package: languages (ISO 639), currencies (ISO 4217), and the country groups of the United Nations (M49), the International Monetary Fund, and the European Union; read them with `json_file`. The functions, their arguments, and the command-line interface are unchanged.

### Changes in 1.2.4 and 1.2.2

Version 1.2.4 gave six long country names used by the International Monetary Fund their own codes (e.g., *Mauritania, Islamic Republic of* gives `MRT`), returned the regional aggregate *Sub-Saharan Africa (excluding high income)* unchanged, and narrowed the regular expressions of six countries. Version 1.2.2 added the example that distinguishes `İstanbul` from `Istanbul` with an ordered pair of rules, regression tests, and version-specific installation instructions.

### Changes in 1.2.0

Version 1.2.0 brings `cconv()` in line with Stata's `pyconvertu` 1.4.2 and `cconv` 1.1.2 and ships their default classification; the full list of changes is in [CHANGELOG.md](https://github.com/econcz/pyconvertu/blob/main/CHANGELOG.md).

- Every input is matched in NFC and without outer whitespace; the multiline flag `re.M` was dropped, so `^` and `$` anchor the whole string.
- The bundled classification is the current ISO 3166-1 list with names in English, French, Czech, Russian, and Chinese, and with three-digit numeric codes as text.
- New `check_classification()` and the alias `convertu`; `ConvertUError` is exported from the package.
- `data` is checked with the rules of `check_classification()` and may also be a dictionary with `records`, `metadata`, and `sources` (a record cannot have a `metadata` or `sources` key); `to` must be a non-empty string; a `None` in `text` stays `None`.
- A classification file that is not valid UTF-8 or contains `NaN` or `Infinity` raises `ConvertUError`, and so does a value that cannot be written as JSON (`NaN`, `Infinity`, and complex numbers included); a file is written through a temporary file in the same folder, which is then renamed over it, so a failed write leaves an existing file unchanged. Elements that are not objects are left out of a written file.
- The command `cconv` keeps every line of the standard input, blank lines included, so that its output lines align with the input lines, and reports errors as `error: …` without a traceback.

## Citing

If you use pyconvertu in your work, please cite the version of the package you used:

pyconvertu, version 1.3.0: From/to Classification Converter [Python package]. [https://github.com/econcz/pyconvertu](https://github.com/econcz/pyconvertu)

```bibtex
@manual{pyconvertu,
  title   = {pyconvertu: From/to Classification Converter},
  author  = {Bolotov, I.},
  note    = {Python package version 1.3.0},
  url     = {https://github.com/econcz/pyconvertu}
}
```

## Acknowledgments

The preparation of versions 1.2.0 and 1.3.0 — code changes, tests, and documentation — was assisted by Claude (Anthropic), an AI assistant.

OpenAI ChatGPT assisted with testing, cross-language comparisons, and documentation for version 1.2.2.

## License

MIT License — see the [LICENSE](https://github.com/econcz/pyconvertu/blob/main/LICENSE) file.
