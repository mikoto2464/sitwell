"""Top-level pages of the main window, in PageStack order."""
from enum import IntEnum


class Page(IntEnum):
    HOME = 0
    POSTURE = 1
    HEALTH = 2
    RECORDS = 3
    SETTINGS = 4
    ACCOUNT = 5
    REVIEW = 6
