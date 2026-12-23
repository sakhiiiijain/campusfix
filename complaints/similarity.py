"""Text similarity between two short complaint descriptions, from 0 to 1.

No model, no external service: every score can be explained to an admin.

1. Lower-case, split into words, drop filler, reduce plurals and verb endings.
2. Map campus synonyms to one word ("faucet" -> "tap", "wifi" -> "internet").
3. Split words into *what* is broken (tap, fan, light) and *how* (leak, dead, noise).
4. Score shared words, letting a misspelling count partially.
5. If both texts name a thing and the things differ, cap the score: a broken fan and a
   broken light in one room are two jobs, however similar the sentences are.
"""

import re
from difflib import SequenceMatcher

STOPWORDS = set(
    """a an and any are as at be been but by can cannot cant could did do does doesnt dont for from
    get gets getting had has have hasnt havent he her here hi his i if im in into is isnt it its
    just keep keeps kept like me my need needs no not of off on or our out over please pls really
    room she since so some someone still than that the their them then there these they thing this
    to too us very was wasnt we were when which while who will with wont would you your sir maam
    kindly asap urgent urgently again always also about after all day days week weeks morning
    night today yesterday month last issue problem complaint fix fixed repair near inside whole
    side completely properly totally now since one two few much many every time times
    hostel floor block""".split()
)

THINGS = {
    "tap": "tap faucet nal spigot",
    "shower": "shower showerhead",
    "toilet": "toilet wc commode loo lavatory",
    "flush": "flush cistern",
    "drain": "drain drainage gutter sewage sewer",
    "sink": "sink washbasin basin",
    "pipe": "pipe pipeline plumbing",
    "fan": "fan",
    "light": "light bulb tubelight tube lamp led lighting",
    "socket": "socket plug outlet plugpoint",
    "switch": "switch switchboard regulator",
    "wire": "wire wiring cable",
    "power": "power electricity current",
    "geyser": "geyser heater boiler",
    "ac": "ac aircon conditioner",
    "cooler": "cooler",
    "purifier": "purifier ro aquaguard dispenser",
    "washer": "washer",
    "door": "door gate",
    "lock": "lock latch bolt padlock",
    "window": "window pane windowpane",
    "mesh": "mesh netting",
    "bed": "bed cot mattress",
    "table": "table desk",
    "chair": "chair stool",
    "cupboard": "cupboard almirah wardrobe closet drawer",
    "ceiling": "ceiling roof",
    "wall": "wall plaster",
    "tile": "tile flooring",
    "internet": "internet wifi lan ethernet network router wlan",
    "projector": "projector",
    "lift": "lift elevator",
    "dustbin": "dustbin bin garbage trash rubbish waste",
    "rodent": "rat rats mouse mice rodent",
    "insect": "insect cockroach roach ant termite bug bedbug mosquito",
    "wasp": "wasp bee hornet hive beehive",
    "monkey": "monkey",
    "dog": "dog",
    "camera": "camera cctv",
    "extinguisher": "extinguisher",
}
FAULTS = {
    "leak": "leak leakage drip seep seepage dribble",
    "dead": "dead broken working work stopped stop damaged damage faulty defective kaput fused "
    "failed fail nonfunctional broke",
    "clog": "clog blocked choke choked jam jammed stuck overflow",
    "noise": "noise noisy loud rattle squeak creak",
    "slow": "slow weak speed",
    "flicker": "flicker blink",
    "spark": "spark shock short",
    "crack": "crack cracked shattered smashed",
    "dirty": "dirty filthy unclean stink smell smelly stain",
    "loose": "loose wobbly hanging",
    "missing": "missing stolen",
}


def _stem(word):
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            word = word[: -len(suffix)]
            if suffix in ("ing", "ed") and len(word) > 3 and word[-1] == word[-2]:
                word = word[:-1]  # dripping -> dripp -> drip
            break
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


def _index(groups):
    return {_stem(w): canon for canon, words in groups.items() for w in words.split()}


_THING_OF = _index(THINGS)
_FAULT_OF = _index(FAULTS)
_THING_WEIGHT, _FAULT_WEIGHT, _OTHER_WEIGHT = 3.0, 1.5, 0.6
DIFFERENT_THING_CAP = 0.35


def _canonical(stem):
    """(word, weight). Unknown words of 5+ letters may be a misspelling of a known thing."""
    if stem in _THING_OF:
        return _THING_OF[stem], _THING_WEIGHT
    if stem in _FAULT_OF:
        return _FAULT_OF[stem], _FAULT_WEIGHT
    if len(stem) >= 5:
        for known, canon in _THING_OF.items():
            if len(known) >= 5 and SequenceMatcher(None, stem, known).ratio() >= 0.84:
                return canon, _THING_WEIGHT
    return stem, _OTHER_WEIGHT


def features(text):
    text = text.lower().replace("wi-fi", "wifi").replace("tube light", "tubelight")
    text = text.replace("washing machine", "washer").replace("'", "").replace("’", "")
    found = {}
    for word in re.findall(r"[a-z]+", text):
        if word in STOPWORDS or (len(word) < 3 and word not in {"ac", "ro", "wc"}):
            continue
        canon, weight = _canonical(_stem(word))
        found[canon] = weight
    return found


def similarity(a, b):
    """Symmetric score between 0 (unrelated) and 1 (same words after normalising)."""
    fa, fb = features(a), features(b)
    if not fa or not fb:
        return 0.0
    shared = sum(w for word, w in fa.items() if word in fb)
    dice = 2 * shared / (sum(fa.values()) + sum(fb.values()))
    # One student writes four words, another writes four sentences. Coverage of the shorter
    # text keeps length from hiding a match.
    coverage = shared / min(sum(fa.values()), sum(fb.values()))
    score = 0.4 * dice + 0.6 * coverage

    things_a = {w for w, weight in fa.items() if weight == _THING_WEIGHT}
    things_b = {w for w, weight in fb.items() if weight == _THING_WEIGHT}
    if things_a and things_b and not things_a & things_b:
        score = min(score, DIFFERENT_THING_CAP)
    return round(min(score, 1.0), 3)
