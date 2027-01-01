"""Small offline intent model. Quoted text is always a literal, never an instruction."""

from collections import Counter
from functools import lru_cache
import math
import re

from native import PALETTES, Window


# These are the whole training corpora. No conversation data or network is involved.
KINDS = {
    "message": ("show text", "write a message", "display words", "greeting label",
                "make a sign", "window that says", "print a title", "hello screen"),
    "counter": ("make a counter", "count clicks", "a tally", "increment or decrement",
                "count things", "keep score", "click tracker", "a scorekeeper"),
    "clock": ("a clock", "show time", "current time", "wall clock", "tell the time",
              "live watch", "local time", "show hours minutes seconds"),
}
COLORS = {
    "mint": ("mint", "green", "teal", "emerald", "seafoam", "turquoise", "jade", "aqua"),
    "blue": ("blue", "sky", "azure", "cobalt", "ocean", "navy", "sapphire", "denim"),
    "violet": ("purple", "violet", "lilac", "lavender", "grape", "iris", "plum", "indigo"),
    "coral": ("coral", "peach", "orange", "red", "salmon", "rose", "pink", "sunset"),
    "gold": ("gold", "honey", "yellow", "amber", "lemon", "sunny", "mustard", "ochre"),
}
DEFAULT = {"message": "hello proof", "counter": "Clicks", "clock": "Local time"}
QUOTES = re.compile(r'''"([^"]*)"|“([^”]*)”|(?<!\w)'([^']*)'(?!\w)|‘([^’]*)’ ''', re.X)
CUE = re.compile(r"\b(?:says?|saying|reads?|called|titled|named|labelled|labeled|with text|"
                 r"displays?|show(?:s|ing)?|writes?|prints?)\s*[:=]?\s+(.+)$", re.I)
STOP = {"a", "an", "the", "make", "or", "to", "and", "with", "for", "in", "that", "show"}


def tokens(text):
    return [w for w in re.findall(r"[a-z]+", text.casefold()) if w not in STOP]


def features(text):
    row = Counter()
    for w in tokens(text):
        row["="+w] += 3
        padded = "^"+w+"$"
        row.update(padded[k:k+3] for k in range(len(padded)-2))
    return row


class Classifier:
    """Cosine nearest centroid with inverse-document weights and an abstention margin."""

    def __init__(self, examples):
        docs = [(label, features(t)) for label, texts in examples.items() for t in texts]
        frequency = Counter(k for _, v in docs for k in v)
        self.idf = {k: 1+math.log((len(docs)+1)/(n+1)) for k, n in frequency.items()}
        self.centers = {k: Counter() for k in examples}
        for label, v in docs:
            self.centers[label].update(self.normalize(v))
        self.centers = {k: self.unit(v) for k, v in self.centers.items()}

    @staticmethod
    def unit(row):
        norm = math.sqrt(math.fsum(v*v for v in row.values())) or 1
        return {k: v/norm for k, v in row.items()}

    def normalize(self, row):
        return self.unit({k: v*self.idf.get(k, 2.) for k, v in row.items()})

    def predict(self, text, default, threshold=.10):
        query = self.normalize(features(text))
        scores = sorted(((math.fsum(v*center.get(k, 0.) for k, v in query.items()), label)
                         for label, center in self.centers.items()), reverse=True)
        (top, label), (second, _) = scores[:2]
        return label if top >= threshold and top-second > .025 else default


@lru_cache(maxsize=1)
def fit():
    return Classifier(KINDS), Classifier(COLORS)


def interpret(text, fallback="mint"):
    if not 0 < len(text) <= 256 or not text.strip() or not text.isprintable():
        raise ValueError("Enter a single prompt up to 256 characters")
    if fallback not in PALETTES:
        raise ValueError("Unknown palette")
    text = text.strip()
    matches = list(QUOTES.finditer(text))
    if len(matches) > 1:
        raise ValueError("Use one quoted message per window")
    kind_model, color_model = fit()
    if matches:
        match, = matches
        literal = next(g for g in match.groups() if g is not None)
        context = text[:match.start()]+" "+text[match.end():]
    else:
        if any(c in text for c in '"“”'):
            raise ValueError("Close the quotation marks around your message")
        context, literal = text, None
        cue = CUE.search(text)
        if cue:
            literal = cue.group(1)
            color = re.search(r"\s+(?:in|on)\s+([a-zA-Z]+)$", literal)
            suffix = ""
            if color and color_model.predict(color.group(1), ""):
                suffix = color.group(1)
                literal = literal[:color.start()]
            context = text[:cue.start(1)]+" "+suffix
            if kind_model.predict(literal, "") in ("clock", "counter"):
                context, literal = text, None
    kind = kind_model.predict(context, "message")
    color = color_model.predict(context, fallback, threshold=.145)
    if literal is None:
        if kind == "message" and not re.search(
                r"\b(window|message|greeting|label|screen|sign|title|text|palette)\b", text, re.I):
            literal, color = text, fallback
        else:
            literal = DEFAULT[kind]
    return Window(kind, literal, color)


def describe(spec):
    verb = {"message": "Show", "clock": "Clock", "counter": "Counter"}[spec.kind]
    if '"' not in spec.text:
        return f'{verb} "{spec.text}" in {spec.color}'
    return f"{verb} “{spec.text}” in {spec.color}"
