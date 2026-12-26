"""Errors whose message is meant to be shown to the user as is."""


class CopilotError(Exception):
    """Something the user can act on."""


class NotFound(CopilotError):
    pass


class Conflict(CopilotError):
    """The action does not fit the current state (no kit yet, already drafted, ...)."""


class BrainError(CopilotError):
    """The language model could not give a usable answer."""
