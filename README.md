# CONVERTU - From/to Classification Converter

Tools for creating and converting between classification systems.

The bundled default classification is the ISO 3166-1 list of countries and territories: alpha-2 (`iso2`), alpha-3 (`iso3`) and numeric codes (`isoN`, three digits as text, e.g. `"004"`; empty for Kosovo) and short names in English, French, Czech, Russian and Chinese (`name_en`, `name_fr`, `name_cs`, `name_ru`, `name_zh`). The regular expressions recognize the codes and the English and French names; the Czech, Russian and Chinese names are output fields (`to="name_cs"`, ...), and a name in these languages is matched only where it is spelled like the English or French one. It is the same file as the default dictionary of the Stata commands `pyconvertu` and `cconv`. Changes between versions are listed in [CHANGELOG.md](CHANGELOG.md).

## Installation

```bash
pip install pyconvertu
```

## Quick example
python:  
```python
from convertu import cconv

print(cconv(to="iso3", text=["Czech Republic", "Slovakia"]))
# ['CZE', 'SVK']
print(cconv(to="name_fr", text="  Afghanistan "))
# Afghanistan (l')
```
bash:  
```bash
cconv -t iso3 'Czech Republic' 'Slovakia'
echo -e "Czech Republic\nSlovakia" | cconv -t iso3
```

## User Reference

```python
cconv(
    data=[...], json_file='...', info=False, dump=False,
    to="...", text="..." | ["...", "..."], *args, **kwargs
)
```

Convert text into a target classification using a JSON mapping, or return mapping/metadata (info/dump modes).

**Matching:** every input string is matched in Unicode normalization form C (NFC) and without leading or trailing whitespace (the characters `str.strip()` removes), so decomposed accents (e.g. `e` followed by U+0301) and padding give the same result as the composed, trimmed text. The regular expressions are case-insensitive (`re.I`, no multiline flag), and the first entry whose `regex` matches wins. A string that matches nothing is returned unchanged.

**Parameters:**  

`data` : *list[dict]*, optional  
A complete classification mapping provided directly as a list of dictionaries. If supplied without `json_file`, this data will be used in-memory for conversions without reading from disk.

`json_file` : *str*, optional  
Path to the classification JSON file. If not provided, the default bundled `classification.json` is used. When `data` is not supplied, this file is loaded and used as the source mapping. When `data` is supplied along with `json_file`, the data is written to `json_file`.

`info` : *bool*, default = *False*  
If *True*, return only metadata/sources entries. No conversion.

`dump` : *bool*, default = *False*  
If *True*, return the full mapping (filtered of metadata/sources). No conversion.

`to` : *str*  
Target field name to return from matched records (e.g., "iso3").

`text` : *str* | *list[str]*  
One string or a list of strings to convert. A single string input yields a single string output; a list yields a list. Strings are matched as NFC without outer whitespace; unmatched strings are returned unchanged.

**Classification passed via `data`**

The JSON must follow the same structure as the bundled classification.json: records with a `regex` key, exactly one `metadata` object and exactly one `sources` list. With `json_file`, the data are written with `json.dump(..., ensure_ascii=False, indent=2)`, which escapes quotes and backslashes itself, so regular expressions need no extra escaping. For a file that works the same in the Stata, R and Julia versions, write word boundaries as `(.*\W)?x(\W.*)?` rather than `\b`, and accented letters as `\xe9` escapes rather than `\u00e9`, as in the bundled file.

```
[
    {
        "regex": "^(.*afgh.*|\\s*AFG\\s*|\\s*AF\\s*|\\s*004\\s*)$",
        "iso2": "AF",
        "iso3": "AFG",
        "isoN": "004",
        "name_ru": "Афганистан",
        "name_cs": "Afghánistán",
        "name_zh": "阿富汗",
        "name_en": "Afghanistan",
        "name_fr": "Afghanistan (l')"
    },
    ...
    {
        "metadata": {
            "* (Footnotes)": "ISO 3166-1 codes for State of Palestine and Kosovo were added to the list",
            "iso2": "ISO 3166-1 alpha-2 code",
            "iso3": "ISO 3166-1 alpha-3 code",
            "isoN": "ISO 3166-1 numeric (numeric-3) code, three digits with leading zeros",
            "name_cs": "Krátký český název",
            "name_en": "English short name",
            "name_fr": "Nom court français",
            "name_ru": "Короткое название на русском языке",
            "name_zh": "中文短名称"
        }
    },
    {
        "sources": [
            "[https://baike.baidu.com/item/国家](百度百科 – 国家（政治地理学名词）)",
            "[https://cs.wikipedia.org/wiki/Seznam_států_světa](Wikipedie – Seznam států světa)",
            ...
        ]
    }
]
```

## License

MIT License — see the [LICENSE](LICENSE) file.
