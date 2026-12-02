"""Advisory PII classification. Works without spaCy, keys, or a network."""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import FrozenSet


PATTERNS = {
    "email": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "phone": re.compile(r"(?<!\d)(?:\+\d{1,3}[- .]?)?(?:\d[- .]?){10}(?!\d)"),
    "street_address": re.compile(r"\b\d{1,5}\s+[\w .-]+\s+(?:street|st|road|rd|avenue|ave|lane|ln|park)\b", re.I),
    "aadhaar": re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)"),
    "pan": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "dob": re.compile(r"\b(?:dob|date of birth|born)\s*[:\-]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", re.I),
}

CLASSIFICATION_RULES = (
    (frozenset({"aadhaar"}), "Critical", "Aadhaar-like identifier on a public page", 90),
    (frozenset({"pan"}), "Critical", "PAN-like identifier on a public page", 90),
    (frozenset({"ssn"}), "Critical", "SSN-like identifier on a public page", 90),
    (frozenset({"street_address", "dob"}), "Critical", "street address and date of birth on a public page", 85),
    (frozenset({"street_address", "phone", "name"}), "High", "name, phone and street address on a public page", 88),
    (frozenset({"phone", "name"}), "High", "phone number and full name on a public page", 85),
    (frozenset({"email", "name"}), "Medium", "email address and full name on a public page", 82),
    (frozenset({"phone"}), "Medium", "phone number on a public page", 80),
    (frozenset({"email"}), "Medium", "email address on a public page", 80),
    (frozenset({"name"}), "Low", "possible name match; confirmation required", 60),
)


@lru_cache(maxsize=1)
def _load_spacy_model():
    import spacy
    return spacy.load("en_core_web_sm")


@dataclass(frozen=True)
class Classification:
    severity: str
    reason: str
    confidence: int
    fields: FrozenSet[str]


def classify(text: str, profile_name: str = "", use_spacy: bool = True) -> Classification:
    text = text or ""
    text = re.sub(r"\s*\[at\]\s*", "@", text, flags=re.I)
    fields = {name for name, pattern in PATTERNS.items() if pattern.search(text)}
    if profile_name and len(profile_name.strip().split()) >= 2 and profile_name.casefold() in text.casefold():
        fields.add("name")
    if use_spacy:
        try:
            nlp = _load_spacy_model()
            entities = {ent.label_ for ent in nlp(text).ents}
            fields.update({"PERSON": "name", "GPE": "location", "ORG": "organization", "DATE": "date"}[e]
                          for e in entities if e in {"PERSON", "GPE", "ORG", "DATE"})
        except (ImportError, OSError):
            pass
    for required, severity, reason, confidence in CLASSIFICATION_RULES:
        if required <= fields:
            return Classification(severity, reason, confidence, frozenset(fields))
    return Classification("Low", "No high-risk personal identifier detected", 55, frozenset(fields))
