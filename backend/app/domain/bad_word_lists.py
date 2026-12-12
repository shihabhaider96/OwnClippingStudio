"""The words that "Hide bad words in captions" masks. Pure data, kept in the project.

One list per language; they are all checked for every caption, because a clip often mixes
languages. Words are written the way they appear in a transcript (one word each, no spaces).
The matcher ignores case, accents, Arabic vowel marks and Devanagari dots, so only the plain
spelling is needed. Add a word here and it is masked everywhere; the lists are a starting point
and are not complete.
"""

from __future__ import annotations

ENGLISH: tuple[str, ...] = (
    "fuck",
    "fucks",
    "fucked",
    "fucker",
    "fuckers",
    "fucking",
    "fuckin",
    "motherfucker",
    "motherfuckers",
    "motherfucking",
    "shit",
    "shits",
    "shitty",
    "shithead",
    "bullshit",
    "bitch",
    "bitches",
    "bastard",
    "bastards",
    "asshole",
    "assholes",
    "dumbass",
    "jackass",
    "dick",
    "dickhead",
    "prick",
    "pussy",
    "cunt",
    "cunts",
    "twat",
    "wanker",
    "bollocks",
    "whore",
    "whores",
    "slut",
    "sluts",
    "nigger",
    "niggers",
    "nigga",
    "niggas",
    "faggot",
    "faggots",
    "retard",
    "retarded",
)

URDU: tuple[str, ...] = (
    "حرامی",
    "حرامزادہ",
    "حرامزادے",
    "کتیا",
    "کنجر",
    "رنڈی",
    "گشتی",
    "بھڑوا",
    "بھڑوے",
    "گانڈو",
    "گانڈ",
    "لنڈ",
    "چوتیا",
    "چوتیے",
    "مادرچود",
    "بہنچود",
    "بھوسڑی",
    "ہیجڑا",
)

HINDI: tuple[str, ...] = (
    "हरामी",
    "हरामज़ादा",
    "हरामजादा",
    "कुतिया",
    "भड़वा",
    "भड़वे",
    "गांडू",
    "गांड",
    "लंड",
    "लौड़ा",
    "लौडा",
    "रंडी",
    "चूतिया",
    "चूतिये",
    "चूत",
    "मादरचोद",
    "बहनचोद",
    "भोसड़ी",
    "भोसड़ीके",
    "बकचोद",
    "चोदू",
)

# Urdu and Hindi written in Latin letters, as transcripts and subtitles often do.
ROMAN: tuple[str, ...] = (
    "harami",
    "haramzada",
    "haramzade",
    "kutiya",
    "randi",
    "gandu",
    "gaand",
    "lund",
    "lauda",
    "chutiya",
    "chutiye",
    "madarchod",
    "behenchod",
    "bhenchod",
    "bhosdike",
    "bhosdi",
    "bakchod",
)

ALL: tuple[str, ...] = (*ENGLISH, *URDU, *HINDI, *ROMAN)
