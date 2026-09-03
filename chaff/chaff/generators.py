"""Decoy content generation.

Turns topic pools into plausible-but-fake actions: search queries, declared
interests, or category clicks. The point is *plausibility* — decoys must look
like something a real person might do, or a profiler simply discards them.

Everything here is deterministic given a ``random.Random`` instance, which
makes runs reproducible when ``general.seed`` is set.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

# Building blocks for search-style decoys. Deliberately generic and evergreen.
_INTENTS = [
    "how to", "best", "cheap", "review of", "what is", "beginner guide to",
    "vs", "near me", "for beginners", "tips for", "is it worth it",
    "problems with", "alternatives to", "history of",
]
_NOUNS_BY_TOPIC = {
    "tech": ["mechanical keyboard", "linux distro", "usb-c hub", "raspberry pi", "e-ink tablet", "nas build"],
    "travel": ["overnight train", "carry-on backpack", "visa on arrival", "hostel vs hotel", "off-season flights"],
    "cooking": ["cast iron seasoning", "sourdough starter", "knife sharpening", "sous vide steak", "miso soup"],
    "finance": ["index funds", "high-yield savings", "roth ira", "expense tracker", "no-fee checking"],
    "health": ["zone 2 cardio", "magnesium glycinate", "sleep hygiene", "desk posture", "couch to 5k"],
    "sports": ["running form", "climbing shoes", "pickleball rules", "cycling cadence", "swim drills"],
    "music": ["audio interface", "modal scales", "vinyl cleaning", "midi keyboard", "reverb pedal"],
    "gaming": ["mechanical mouse", "backlog rpg", "coop roguelike", "controller drift", "handheld emulation"],
    "gardening": ["raised beds", "companion planting", "compost bin", "drip irrigation", "seed starting"],
    "automotive": ["tire rotation", "brake pads", "oil viscosity", "roof rack", "winter tires"],
}
_GENERIC_NOUNS = [
    "storage boxes", "noise-cancelling headphones", "standing desk", "water filter",
    "wool socks", "reusable bottle", "label maker", "power strip",
]
_WILDCARD_TOPICS = [
    "competitive dog grooming", "medieval falconry", "antique typewriters",
    "extremophile biology", "obscure board games", "lighthouse tourism",
    "artisanal cheese caves", "vintage synthesizers", "cave diving",
]

ACTION_KINDS = ("search", "interest", "click")


@dataclass(frozen=True)
class Decoy:
    """A single fabricated action to be handed to a sink."""
    kind: str          # one of ACTION_KINDS
    topic: str         # the topic pool it was drawn from (or "wildcard")
    payload: str       # the actual query / interest label / category
    locale: str


class Generator:
    """Produces :class:`Decoy` objects from the configured topic pools."""

    def __init__(
        self,
        topics: list[str],
        locales: list[str],
        query_style: str = "mixed",
        absurdity: float = 0.15,
        rng: random.Random | None = None,
    ) -> None:
        self.topics = list(topics)
        self.locales = list(locales) or ["en-US"]
        self.query_style = query_style
        self.absurdity = absurdity
        self.rng = rng or random.Random()

    def _pick_topic(self) -> tuple[str, bool]:
        if self.rng.random() < self.absurdity:
            return self.rng.choice(_WILDCARD_TOPICS), True
        return self.rng.choice(self.topics), False

    def _noun_for(self, topic: str, wildcard: bool) -> str:
        if wildcard:
            return topic
        pool = _NOUNS_BY_TOPIC.get(topic, []) + _GENERIC_NOUNS
        return self.rng.choice(pool)

    def _kind(self) -> str:
        if self.query_style == "mixed":
            return self.rng.choice(ACTION_KINDS)
        return self.query_style

    def next(self) -> Decoy:
        topic, wildcard = self._pick_topic()
        noun = self._noun_for(topic, wildcard)
        kind = self._kind()
        locale = self.rng.choice(self.locales)

        if kind == "search":
            intent = self.rng.choice(_INTENTS)
            payload = f"{intent} {noun}".strip()
        elif kind == "interest":
            payload = topic if not wildcard else noun
        else:  # click
            payload = f"category:{topic}" if not wildcard else f"category:{noun}"

        label = "wildcard" if wildcard else topic
        return Decoy(kind=kind, topic=label, payload=payload, locale=locale)

    def batch(self, n: int) -> list[Decoy]:
        return [self.next() for _ in range(max(0, n))]
