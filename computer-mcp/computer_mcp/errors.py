class ToolError(Exception):
    """Expected failure, message goes to the model as 'error: ...'."""


class Blocked(Exception):
    """Call hit a deny rule. Message is the rule text."""


class Stopped(Exception):
    pass


class Paused(Exception):
    pass


class UserActive(Exception):
    pass


class NotApplicable(Exception):
    """This input method does not apply to the element; try the next one."""
