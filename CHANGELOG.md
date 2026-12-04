# Changelog

All notable changes to this project are documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [1.2.0] – 2026-12-04

Version 1.2.0 brings `cconv()` in line with the Stata commands `pyconvertu` 1.4.2 and `cconv` 1.1.3 and ships their default classification. The preparation of version 1.2.0 — code changes, tests and documentation — was assisted by Claude (Anthropic), an AI assistant.

### Changed

- Every input string is matched in Unicode normalization form C (NFC) and without leading or trailing whitespace (the characters `str.strip()` removes), so decomposed accents (e.g. `e` followed by U+0301) and padding give the same result as the composed, trimmed text. A string that matches nothing is returned unchanged, as before.
- The regular expressions are compiled with `re.I` only: the multiline flag `re.M` was dropped, so `^` and `$` anchor the whole string and a value such as `"AF\nAtlantis"` no longer matches a line.
- The bundled `classification.json` is the current ISO 3166-1 list of the Stata commands (the -1_All sheet of their workbook): alpha-2, alpha-3 and numeric codes and short names in English, French, Czech, Russian and Chinese (new fields `name_cs`, `name_ru`, `name_zh`), the numeric codes as three-digit text (`"004"`, not `"4"`; Kosovo has no numeric code). The regular expressions take only the English and French names and the three codes (the Czech, Russian and Chinese names are output fields), every code and English or French name matches exactly one entry, and the metadata and the seven sources were updated.

### Added

- Tests (pytest): every code and English or French name of the bundled classification converts to its own entry (to any of the eight fields), also decomposed (NFD) and padded; unmatched text is returned unchanged; the JSON writer of `cconv(data=..., json_file=...)` reproduces the bundled file byte for byte; the command-line interface.
- This changelog.

## [1.1.0] – 2025-12-21

Earlier versions are described in the commit history; 1.0.6 (2025-08-25) was the complete redesign with `cconv()` (`data`, `json_file`, `info`, `dump`, `to`, `text`) and the command-line interface `cconv`.
