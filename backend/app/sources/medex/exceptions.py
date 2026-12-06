"""MedEx adapter errors. `code` is stable and shown to admins / returned as data_status."""


class MedexError(Exception):
    CODES = ("not_authorized", "unreachable", "http_error", "parse_error", "not_found", "mismatch", "blocked")

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class MedexParseError(MedexError):
    """The page did not have the expected structure (MedEx changed its HTML, or it isn't a brand page)."""

    def __init__(self, message):
        super().__init__(message, "parse_error")
