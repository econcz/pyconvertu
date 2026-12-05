class ConvertUError(Exception):
    """
    Exception raised by convertu for invalid inputs and unusable files.

    A ConvertUError is raised for a malformed classification (`data` or
    `check_classification()`); for a classification file that cannot be
    found, read, or parsed, including one that is not valid UTF-8 or that
    contains `NaN` or `Infinity`; for a classification that cannot be
    written (an unusable path, or a value that cannot be written as JSON,
    e.g., a NaN or a complex number; an existing file is left unchanged
    either way); and for an invalid `to`, `text`, `info`, or `dump`. The
    command `cconv` prints the message as `error: …` and exits with
    status 1. An optional error code is appended to the message:
    `[Code: …]` by str() and `(Code: …)` in the exception arguments;
    as_dict() returns `{"error": …, "code": …}`. It is the counterpart of
    ConvertUError in ConvertU.jl and of the error identifier
    `convertu:error` in mconvertu.

    Parameters
    ----------
    message : str, optional
        Description of the error. Defaults to a generic convertu message.

    code : int or str, optional
        Error code or identifier for downstream handling.

    Usage
    -----
    raise ConvertUError("Mapping JSON must be a list of objects", code=7102)
    """
    def __init__(self, message: str              = "An error occurred in "
                                                   "convertu",
                       code:    int | str | None = None):
        self.message = message
        self.code    = code
        full_message = f"{message} (Code: {code})" if code is not None         \
                                                   else message
        super().__init__(full_message)

    def __str__(self) -> str:
        return self.message if self.code is None                               \
                            else f"{self.message} [Code: {self.code}]"

    def as_dict(self) -> dict:
        return {"error": self.message, "code": self.code}
