"""Chaff — a personal data-obfuscation / profile-noise engine.

Chaff generates plausible-but-fake activity ("decoys") to dilute the accuracy
of the behavioural/advertising profile built about *your own* accounts. It is a
privacy self-defence tool in the tradition of TrackMeNot, AdNauseam and Noiszy.

Nothing is sent anywhere while ``general.dry_run`` is true (the default): the
engine only prints what it *would* do. See README.md before turning it off.
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
