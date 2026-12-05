__version__ = "1.2.0"

from .convertu import cconv, check_classification, ConvertUError
from .        import convertu          # callable: convertu(...) is cconv(...)

__all__ = [
    "cconv",
    "convertu",
    "check_classification",
    "ConvertUError",
    "__version__"
]
