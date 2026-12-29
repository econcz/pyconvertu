import os
from   os        import path
from   re        import compile, Pattern, I, error as RegexError
from   typing    import Any
from   importlib import resources
from   json      import load, dumps, JSONDecodeError
from   unicodedata import normalize
from   sys       import modules
from   types     import ModuleType
from   stat      import S_IMODE, S_ISDIR, S_ISREG
from   errno     import EACCES, EEXIST, EISDIR, ELOOP, ENOENT
from   secrets   import token_hex
from   numbers   import Complex, Real

from   .errors   import ConvertUError

def _default_json_path() -> str:
    """
    Return the path of the bundled `classification.json`: the ISO 3166-1
    list of countries and territories, the default of all versions. Five
    ancillary classifications are in the same folder.
    """
    return str(resources.files("convertu").joinpath("classification.json"))

def _sources(src: Any) -> list[str] | None:
    """
    Return `sources` as a list of strings (a single string is accepted), or
    None if it is not a non-empty list of strings.
    """
    if  isinstance(src, str):
        return [src]
    if  isinstance(src, list) and src and all(isinstance(s, str) for s in src):
        return src
    return None

def _parse(x: Any) -> tuple[list, dict, Any]:
    """
    Split a classification into (records, metadata, sources) with the rules
    of `check_classification()`, which uses it, as does `cconv()` for
    `data`. Raise ConvertUError for the first failed check. A record of the
    dict shape with a `metadata` or `sources` key is rejected: it would be a
    wrapper in the list shape that `cconv()` writes.
    """
    # shape B: named top level
    if  isinstance(x, dict):
        if  not all(k in x for k in ("records", "metadata", "sources")):
            raise ConvertUError("a dict `data` needs the keys `records`, "
                                "`metadata`, and `sources`")
        md, src, records = x["metadata"], x["sources"], x["records"]
    # shape A: wrappers inside a list
    elif isinstance(x, list):
        i_meta = [i for i, d in enumerate(x)
                  if isinstance(d, dict) and "metadata" in d]
        i_src  = [i for i, d in enumerate(x)
                  if isinstance(d, dict) and "sources"  in d]
        if  len(i_meta) != 1:
            raise ConvertUError("exactly one `metadata`")
        if  len(i_src)  != 1:
            raise ConvertUError("exactly one `sources`")
        md      = x[i_meta[0]]["metadata"]
        src     = x[i_src[0]]["sources"]
        records = [d for i, d in enumerate(x)
                   if i not in (i_meta[0], i_src[0])]
    else:
        raise ConvertUError("`data` must be a list or a dict")
    # type checks (no enforced keys)
    if  not isinstance(md, dict) or not md:
        raise ConvertUError("`metadata` must be a non-empty dict")
    if  _sources(src) is None:
        raise ConvertUError("`sources` must be a non-empty list of strings")
    if  not isinstance(records, list) or not records:
        raise ConvertUError("need at least one record")
    # a wrapper key in a record (possible in shape B only: in shape A, such
    # an element is the wrapper) would make it a wrapper in the written file
    if  any(isinstance(d, dict) and ("metadata" in d or "sources" in d)
            for d in records):
        raise ConvertUError("a record cannot have a `metadata` or `sources` "
                            "key")
    if  not any(isinstance(d, dict) and isinstance(d.get("regex"), str) and
                d["regex"] for d in records):
        raise ConvertUError("at least one record needs non-empty `regex`")
    return records, md, src

def _flag(value: Any, name: str) -> bool:
    """
    Return the flag `info` or `dump` as a bool: True, False, 1, and 0 are
    accepted. Raise ConvertUError otherwise.
    """
    if  isinstance(value, (bool, int, float)) and value in (0, 1):
        return bool(value)
    raise ConvertUError(f"`{name}` must be true or false")

def _has_complex(x: Any) -> bool:
    """
    Return True if `x` holds a complex number (a `complex` or any other
    `numbers.Complex` that is not real, e.g., `numpy.complex64`, also one
    with a NaN part) anywhere `json.dumps()` looks: `x` itself, an element
    of a list or tuple, or a key or value of a dict, at any depth. Each
    list, tuple, or dict is visited once, so a circular reference ends the
    walk (`json.dumps()` reports it).
    """
    stack, seen = [x], set()
    while stack:
        v = stack.pop()
        if  isinstance(v, Complex) and not isinstance(v, Real):
            return True
        if  isinstance(v, (dict, list, tuple)) and id(v) not in seen:
            seen.add(id(v))
            stack.extend(v)                            # the keys of a dict
            if  isinstance(v, dict):
                stack.extend(v.values())
    return False

def _device_folder(p: str) -> bool:
    """
    Return True if the folder that holds the path `p` has a real path
    (`os.path.realpath(strict=True)`) under `/dev/` or `/proc/`, e.g., for
    `/dev/stdout`, `/dev/fd/1`, or `/proc/self/fd/1`. `_write()` does not
    follow a link there and writes such a path directly: on Linux,
    `/proc/self/fd/1` is a link whose text is `pipe:[N]`, which names no
    file, or the path of a redirected file, which a rename would replace
    while the shell keeps writing to the old one; on macOS, `/dev/fd/1` is
    not a link and is a regular file when the output goes to a file. The
    folder of `/dev/../x` is `/`, not under `/dev/`. A folder that cannot
    be resolved gives False.
    """
    try:
        real = path.realpath(path.dirname(p) or os.curdir, strict=True)
    except (OSError, ValueError):
        return False
    return (real + "/").startswith(("/dev/", "/proc/"))

def _write(file: str, out: bytes) -> None:
    """
    Write the bytes `out` to `file` so that a failure leaves an existing
    file unchanged: through a new temporary file in the same folder
    (`.<name>.<random>.tmp`), renamed over the destination with
    `os.replace()`. A symbolic link is written through (the file it points
    to is replaced, and the link stays a link): it is followed one hop at a
    time, up to 40 links, with its text as written (an absolute text
    replaces the path, a relative one is joined to the folder of the link,
    and `..` or a final "/" is not normalized away), so a link that the OS
    cannot follow (e.g., `absent/../victim` with no folder `absent`, or
    `victim/` with `victim` a file) is refused and changes nothing, as is a
    destination with an empty final name; an existing file that the user
    cannot write (e.g., mode 444) is refused, as `open()` would refuse it;
    an existing file keeps its permission bits (the owner becomes the user,
    as for any new file), and a new one gets those of `open()` (0o666 less
    the umask). A path in a folder whose real path is under `/dev/` or
    `/proc/` (e.g., `/dev/stdout`, `/dev/fd/1`, or `/proc/self/fd/1`),
    given or reached through a link, is not followed further and is
    written directly (no temporary file, no rename), also when the
    standard output goes to a file, as is an existing destination that is
    neither a regular file nor a folder (e.g., a named pipe), which cannot
    be replaced; `/dev/../<folder>/<file>` is in `<folder>`, not in
    `/dev/`, and is written through a temporary file. On any failure, the
    temporary file is removed and ConvertUError("Unable to write to
    <file>: <reason>") is raised.
    """
    tmp = None                                         # the temporary file,
    try:                                               # once created
        # follow a symbolic link one hop at a time, as text: an absolute
        # link text replaces the path, a relative one is joined to the
        # folder of the link; nothing is normalized (realpath would drop
        # `absent/..` and a final "/"), so the OS judges the result
        # (the path as given and after every hop: a path in a folder under
        # /dev/ or /proc/ is not followed further but written directly)
        target, hops = file, 0
        direct = _device_folder(target)
        while not direct and path.islink(target):
            if  hops == 40:                            # as R: 40 links at most
                raise OSError(ELOOP, os.strerror(ELOOP))
            hops += 1
            target = path.join(path.dirname(target), os.readlink(target))
            direct = _device_folder(target)
        if  direct:                                    # e.g., /dev/stdout,
            with open(target, "wb") as f:              # also to a file: no
                f.write(out)                           # temporary file, no
            return                                     # rename
        try:
            st = os.stat(target)
        except FileNotFoundError:
            st = None                                  # a new file
        folder, name = path.split(target)
        if  st is not None and S_ISDIR(st.st_mode):
            raise IsADirectoryError(EISDIR, os.strerror(EISDIR))
        if  st is not None and not S_ISREG(st.st_mode):
            with open(target, "wb") as f:              # a device or a named
                f.write(out)                           # pipe, which cannot
            return                                     # be replaced
        if  st is not None and not os.access(target, os.W_OK):
            raise PermissionError(EACCES, os.strerror(EACCES))
        if  not name:                                  # "" or a trailing "/"
            raise FileNotFoundError(ENOENT, os.strerror(ENOENT))
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY",
                                                               0)
        for _ in range(100):                           # a name not yet taken
            candidate = path.join(folder, f".{name[:50]}.{token_hex(4)}.tmp")
            try:                                       # umask for a new file,
                fd = os.open(candidate, flags,         # private until chmod
                             0o666 if st is None else 0o600)
            except FileExistsError:
                continue
            tmp = candidate
            break
        else:
            raise FileExistsError(EEXIST, os.strerror(EEXIST))
        with os.fdopen(fd, "wb") as f:                 # write, flush, close
            f.write(out)
        if  st is not None:
            os.chmod(tmp, S_IMODE(st.st_mode))         # the permission bits
        os.replace(tmp, target)
        tmp = None                                     # renamed: nothing left
    except (OSError, ValueError) as e:
        reason = getattr(e, "strerror", None) or str(e)
        raise ConvertUError(f"Unable to write to {file}: {reason}")
    finally:
        if  tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass

def check_classification(x: list[dict] | dict) -> bool:
    """
    Validate a classification, e.g., one read with `json.load()`.

    Two shapes are accepted, as by `check_classification()` in rconvertu,
    ConvertU.jl, and mconvertu:

    - a list of records with one `metadata` and one `sources` entry (the
      layout of a classification file such as the bundled
      `classification.json`);
    - a dict with the keys `records`, `metadata`, and `sources`.

    `metadata` must be a non-empty dict, `sources` a non-empty list of
    strings (or a single string), `records` a non-empty list, and at least
    one record must have a non-empty `regex`; no other keys are enforced.
    A record cannot have a `metadata` or `sources` key (in the list shape,
    an element with such a key is the `metadata` or `sources` entry).
    Elements that are not dicts are ignored, and `cconv()` leaves them out
    of a written file. The same rules, with the same messages, apply to
    `data` in `cconv()`.

    This is a structural check: it does not test that the patterns
    compile, that every record can be reached, that an input matches only
    one record, or that the values can be written as JSON (e.g., a NaN or
    a complex number cannot). A file read with `json_file` in `cconv()` is
    checked only for being a JSON array.

    Parameters
    ----------
    x : list[dict] | dict
        The classification.

    Returns
    -------
    bool
        True if `x` is valid.

    Raises
    ------
    ConvertUError
        If `x` is not a valid classification; the message names the first
        failed check (e.g., "exactly one `metadata`").

    Examples
    --------
    >>> from json import load
    >>> from convertu import check_classification
    >>> from convertu.convertu import _default_json_path
    >>> with open(_default_json_path(), encoding="utf-8") as f:
    ...     check_classification(load(f))
    True
    """
    _parse(x)
    return True

def cconv(
    data: list | dict | None = None,  json_file: str             | None = None,
    info: bool               = False, dump:      bool                  = False,
    to:   str                = '',    text:      str | list[str] | None = None,
    *args, **kwargs
) -> Any:
    """
    Convert text into a target classification with a JSON mapping of
    regular expressions, or return the metadata or the records.

    Each string is matched in Unicode normalization form C (NFC) and
    without leading or trailing whitespace (the characters `str.strip()`
    removes), case-insensitively (`re.I`, no multiline flag). The records
    are tried in the order of the file, and the value of the field `to` of
    the first record whose `regex` matches is returned; a string that
    matches nothing is returned unchanged. See How Matching Works in the
    README.

    Parameters
    ----------
    data : list[dict] | dict, optional
        A classification supplied directly, in either shape that
        `check_classification()` accepts (and checked with its rules): the
        layout of a classification file (records, one `metadata`, and one
        `sources` entry) or a dict with the keys `records`, `metadata`, and
        `sources` (a single string in `sources` becomes a list). A record
        cannot have a `metadata` or `sources` key, and elements that are
        not dicts are ignored. Without `json_file`, it is used for the
        conversion; with `json_file`, it is written to that file in the
        layout of a classification file, without the elements that are
        not dicts, as `json.dumps(..., ensure_ascii=False, indent=2)`
        formats it (UTF-8, LF line breaks), and the path of the file is
        returned. Only the built-in JSON types can be written: dict, list
        (a tuple becomes a list), str, int, float, bool, and None, with
        their subclasses (e.g., `numpy.float64`); a NaN, an infinite
        number, and a complex number are not JSON. The complete text is
        built first and written to a temporary file in the same folder,
        which is then renamed over the destination (`os.replace()`): a
        symbolic link is written through (the link stays), followed one
        link at a time with its text as written (`..` and a final "/"
        are left to the OS, so a link that the OS cannot follow, e.g.,
        `absent/../victim` with no folder `absent`, is refused), up to 40
        links; an existing file that cannot be written (e.g., mode 444)
        is refused; an existing file keeps its permission bits; a failure
        leaves an existing file unchanged and no temporary file behind;
        and a path in a folder under `/dev/` or `/proc/` (e.g.,
        `/dev/stdout`, also through a link) and a named pipe are written
        directly.

    json_file : str, optional
        Path of a classification JSON file in UTF-8 (a leading `~` is the
        home folder); the bundled `classification.json` by default (five
        ancillary files are beside it). Read when `data` is not supplied;
        a key repeated in a record keeps its last value, and `NaN`,
        `Infinity`, and `-Infinity`, which are not JSON, are refused.

    info : bool, default = False
        Return the `metadata` and `sources` entries. No conversion. True,
        False, 1, and 0 are accepted.

    dump : bool, default = False
        Return the records (without the `metadata` and `sources`
        entries). No conversion. True, False, 1, and 0 are accepted.

    to : str
        The field to return from the matched record, e.g., "iso3": a
        non-empty string, required unless `info` or `dump` is set, or `data`
        is written to `json_file`. Records without this field are skipped;
        if no record has it, the text is returned unchanged.

    text : str | list[str], optional
        The text to convert: a string gives one value, a list gives a list
        of the same length, None gives []. A None in the list stays None.

    Returns
    -------
    Any
        - `info=True`: the `metadata` and `sources` entries (a list of
          dicts).
        - `dump=True`: the records (a list of dicts).
        - `data` and `json_file`: the path of the written file (`json_file`
          with a leading `~` expanded).
        - Otherwise: one value for a string `text`, a list for a list.
          Each value is the field `to` of the matched record as stored: a
          string in the bundled classification; a number, boolean, list,
          or dict where a custom classification has one. A JSON null, or
          no match, returns the input unchanged (not normalized or
          trimmed).

    Raises
    ------
    ConvertUError
        For an invalid `data`, `info`, `dump`, `to`, or `text`; for a
        classification file that cannot be found, read, or parsed, that
        is not valid UTF-8 ("Invalid JSON in <path>: not valid UTF-8"),
        that contains `NaN`, `Infinity`, or `-Infinity` ("Invalid JSON in
        <path>: <token> is not valid JSON", with the token as written:
        NaN, Infinity, or -Infinity), or that is not a list of objects;
        and for a file that cannot be written (e.g., a read-only file, a
        folder that does not exist or cannot be written, or a symbolic
        link that the OS cannot follow or that leads through more than 40
        links: "Too many levels of symbolic links") or a `data` that
        cannot be written as JSON: "Unable to write to <path>: <reason>".
        The reason is "NaN and Infinity are not valid JSON" for a NaN or
        an infinite number, "complex numbers are not valid JSON" for a
        complex number (also one with a NaN part), Python's "Object of
        type ... is not JSON serializable" for an object of another type
        (e.g., a set or a NumPy number such as `numpy.float32` or
        `numpy.int64`), and Python's message for a string with an unpaired
        surrogate or a circular reference. A failed write leaves an
        existing file unchanged.

    Examples
    --------
    >>> from convertu import cconv
    >>> cconv(to="iso3", text=["Czech Republic", "Slovakia"])
    ['CZE', 'SVK']
    >>> cconv(to="name_fr", text="  Afghanistan ")
    "Afghanistan (l')"
    >>> cconv(to="isoN", text=["Kosovo", "Atlantis"])
    ['', 'Atlantis']
    """
    info, dump = _flag(info, "info"), _flag(dump, "dump")

    # retrieve the metadata/sources and classification
    if data is not None:                               # read from the argument
        records, md, src = _parse(data)
        if  isinstance(data, dict):                    # shape B -> shape A
            data = records + [{"metadata": md}, {"sources": _sources(src)}]
        elif isinstance(src, str):                     # one string -> a list
            data = [{**d, "sources": [src]}
                    if isinstance(d, dict) and "sources" in d else d
                    for d in data]
        if  json_file is not None:
            json_file = path.expanduser(json_file)
            data = [d for d in data if isinstance(d, dict)]  # objects only
            if  _has_complex(data):                    # also with a NaN part
                raise ConvertUError(f"Unable to write to {json_file}: "
                                    "complex numbers are not valid JSON")
            try:                                       # the complete text,
                out = dumps(data, ensure_ascii=False,  # before anything is
                            indent=2,                  # written (no NaN or
                            allow_nan=False).encode("utf-8")  # Infinity)
            except ValueError as e:
                if  str(e).startswith("Out of range float values"):
                    raise ConvertUError(f"Unable to write to {json_file}: "
                                        "NaN and Infinity are not valid JSON")
                raise ConvertUError(f"Unable to write to {json_file}: {e}")
            except (TypeError, RecursionError) as e:
                raise ConvertUError(f"Unable to write to {json_file}: {e}")
            _write(json_file, out)                     # temporary file, then
            return json_file                           # renamed over it
    else:                                              # read from the file
        if  json_file is None:
            json_file = _default_json_path()
        else:
            json_file = path.expanduser(json_file)
        if  not path.isfile(json_file):
            raise ConvertUError(f"Classification file not found: {json_file}")
        def not_json(token: str) -> Any:               # NaN, Infinity, and
            raise ConvertUError(f"Invalid JSON in {json_file}: {token} is "
                                "not valid JSON")      # -Infinity as written
        try:
            with open(json_file, encoding="utf-8") as f:
                data = load(f, parse_constant=not_json)
        except JSONDecodeError as e:
            raise ConvertUError(f"Invalid JSON in {json_file}: {e}")
        except UnicodeDecodeError:
            raise ConvertUError(f"Invalid JSON in {json_file}: not valid "
                                "UTF-8")
        except OSError as e:
            raise ConvertUError(f"Unable to read {json_file}: {e}")
        if  not isinstance(data, list):
            raise ConvertUError("Mapping JSON must be a list of objects")
    metadata                             = [
        d for d in data
        if isinstance(d, dict) and ('metadata'     in d or
                                    'sources'      in d)
    ]
    classification: list[dict[str, Any]] = [
        d for d in data
        if isinstance(d, dict) and ('metadata' not in d and
                                    'sources'  not in d)
    ]

    # return metadata/sources or classification
    if  info:
        return metadata                                # return metadata
    if  dump:
        return classification                          # return classification

    # process arguments
    if  not isinstance(to, str) or not to:
        raise ConvertUError("`to` must be a non-empty string")
    if   text is None:
        items: list[str | None] = []
        single_input = False
    elif isinstance(text, str):
        items = [text]
        single_input = True
    elif isinstance(text, list) and all(isinstance(s, str) or s is None
                                        for s in text):
        items = text
        single_input = False
    else:
        raise ConvertUError("`text` must be a string, a list of strings, or "
                            "None")

    # precompile regex patterns once
    compiled: list[tuple[Pattern[str], dict[str, Any]]] = []
    for r in classification:
        p = r.get('regex')
        if  to in r and isinstance(p, str) and p:
            try:
                compiled.append((compile(p, I), r))
            except RegexError:
                continue
    if  items and not compiled:
        return text if single_input else items

    # convert compiled: match Unicode NFC (e + U+0301 as U+00E9) without
    # outer whitespace, as Stata's pyconvertu and cconv do, and keep s for
    # the unmatched case (a None stays None)
    def convert_one(s: str | None) -> Any:
        if  s is None:
            return None
        t = normalize('NFC', s).strip()                # NFC, trimmed
        for p, r in compiled:
            if  p.search(t):
                val = r.get(to)
                return s if val is None else val       # return converted text
        return s                                       # return original  text

    result = [convert_one(s) for s in items]
    return result[0] if single_input else result

# alias, as in rconvertu, ConvertU.jl, and mconvertu: the package attribute
# `convertu` is this module (`convertu.convertu`), made callable as cconv(),
# so that both `convertu(...)` and `import convertu.convertu` work
class _CallableModule(ModuleType):
    def __call__(self, *args, **kwargs):
        return cconv(*args, **kwargs)

modules[__name__].__class__ = _CallableModule
