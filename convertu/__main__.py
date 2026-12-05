from   __future__ import annotations
import signal
import sys
import argparse
from   convertu   import cconv, ConvertUError, __version__
from   typing     import Any, TextIO
from   json       import dumps

def _print_human_readable(obj: Any) -> None:
    """
    Pretty-print JSON-like Python objects with UTF-8 characters preserved.
    """
    print(dumps(obj, ensure_ascii=False, indent=2))

def _read_lines(stream: TextIO) -> list[str]:
    """
    Return the lines of `stream` without their line breaks (a line feed,
    or a carriage return and a line feed) and with nothing else removed:
    blank and whitespace-only lines are kept, so that every input line
    gives one output line.
    """
    try:                                   # split at line feeds only, keep
        stream.reconfigure(newline="\n",   # carriage returns as read, and
                           errors="strict")  # report undecodable bytes
    except (AttributeError, ValueError):
        pass
    lines = []
    for line in stream:
        if line.endswith("\n"):
            line = line[:-2] if line.endswith("\r\n") else line[:-1]
        lines.append(line)
    return lines

def main() -> int:
    # make SIGPIPE behave like a normal EOF on Unix
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    # prefer UTF-8 on stdout for consistent output
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="Convert text into a target classification with a JSON "
                    "mapping of regular expressions.",
        epilog="One result is printed per input, each on its own line; an "
               "input that matches nothing is printed unchanged. Exit "
               "status: 0 on success; 1 for a missing --to or input, an "
               "unusable classification file, or text that cannot be "
               "decoded from the standard input or encoded for the output "
               "(with a message 'error: ...' on the standard error); 2 for "
               "invalid options."
    )
    parser.add_argument(
        "-v", "--version", action="version",
        version=f"%(prog)s {__version__}",
        help="Print the version and exit."
    )
    parser.add_argument(
        "-s", "--source", dest="source", default=None, metavar="PATH",
        help="Path of a classification JSON file (default: the bundled file)."
    )
    parser.add_argument(
        "-t", "--to", dest="to", default=None, metavar="FIELD",
        help="The field to return, e.g., iso3 (required unless --info or "
             "--dump)."
    )
    parser.add_argument(
        "--info", action="store_true",
        help="Print the metadata and sources as JSON (takes precedence over "
             "--dump)."
    )
    parser.add_argument(
        "--dump", action="store_true",
        help="Print the records as JSON."
    )
    parser.add_argument(
        "text", nargs="*",
        help="The inputs to convert. Without them, every line of the "
             "standard input is one input, with only its line break removed "
             "(blank and whitespace-only lines are kept)."
    )
    try:
        args = parser.parse_args()
        if args.info:                          # --info before --dump
            result = cconv(json_file=args.source, info=True)
            _print_human_readable(result)
            return 0
        if args.dump:
            result = cconv(json_file=args.source, dump=True)
            _print_human_readable(result)
            return 0
        if not args.to:
            print("error: --to/-t is required unless using --info or --dump",
                  file=sys.stderr)
            return 1

        # if no positional args, read stdin: one item per line, without its
        # line break only, so that the output lines align with the input
        inputs = list(args.text)
        if not inputs and sys.stdin is not None and not sys.stdin.isatty():
            inputs = _read_lines(sys.stdin)
        if not inputs:
            print("error: provide at least one input text (args or STDIN)",
                  file=sys.stderr)
            return 1

        # a list in, a list out: one line per input (also when a value of a
        # custom classification is itself a list)
        for item in cconv(json_file=args.source, to=args.to, text=inputs):
            print(item)
        return 0
    except ConvertUError as e:                 # e.g., an unusable --source
        print(f"error: {e}", file=sys.stderr)
        return 1
    except UnicodeDecodeError as e:            # the standard input
        print(f"error: the standard input cannot be decoded as {e.encoding}: "
              f"{e.reason}", file=sys.stderr)
        return 1
    except UnicodeEncodeError as e:            # the standard output
        print(f"error: the output cannot be encoded as {e.encoding}: "
              f"{e.reason}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        return 0
    except KeyboardInterrupt:
        return 130

if __name__ == "__main__":
    sys.exit(main())
