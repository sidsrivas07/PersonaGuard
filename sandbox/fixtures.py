"""All identities and exposures here are invented for the local sandbox."""

import json
from pathlib import Path


def gallery_images():
    """Metadata only; image bytes remain in the gitignored local gallery."""
    manifest = Path(__file__).with_name("gallery_manifest.json")
    return json.loads(manifest.read_text())["images"]


def matchable_gallery_paths():
    """Manifest-allowlisted scan images, relative to sandbox/gallery."""
    return {item["file"] for item in gallery_images() if item["role"] in ("portrait", "group")}

PERSONAS = {
    "member1@example.invalid": {"name": "Demo Member One", "city": "Harbor City"},
    "member2@example.invalid": {"name": "Demo Member Two", "city": "Maple City"},
    "member3@example.invalid": {"name": "Demo Member Three", "city": "Stone City"},
    "zero@example.invalid": {"name": "Zero Exposure", "city": "Quiet City"},
    "collision@example.invalid": {"name": "Demo Member One", "city": "Distant City"},
}

PAGES = [
    {"id": "m1-name", "email": "member1@example.invalid", "source": "social", "kind": "social", "title": "Demo Member One profile", "severity": "Low", "category": "Social profile", "status": "needs_confirmation", "body": "Demo Member One shares photography tips."},
    {"id": "m1-email", "email": "member1@example.invalid", "source": "news", "kind": "news", "title": "Demo Member One blog bio", "severity": "Medium", "category": "Contact info", "status": "Open", "body": "Demo Member One writes here. Contact: member1 [at] example.invalid"},
    {"id": "m1-phone", "email": "member1@example.invalid", "source": "directory", "kind": "directory", "title": "Demo Member One directory listing", "severity": "High", "category": "Personal details", "status": "Open", "body": "Demo Member One, +91-90000 11111, 42 Fiction Lane, Harbor City."},
    {"id": "m1-id", "email": "member1@example.invalid", "source": "forum", "kind": "forum", "title": "Demo Member One pasted ID", "severity": "Critical", "category": "Personal details", "status": "Open", "body": "Demo Member One fake PAN-style ID: FAKED1234Z. This identifier is invented."},
    {"id": "m1-collision", "email": "member1@example.invalid", "source": "directory", "kind": "directory", "title": "Demo Member One in Distant City", "severity": "Low", "category": "Personal details", "status": "needs_confirmation", "body": "Demo Member One, age 62, Distant City. Different person from Harbor City."},
    {"id": "m2-social", "email": "member2@example.invalid", "source": "social", "kind": "social", "title": "Demo Member Two social page", "severity": "Low", "category": "Social profile", "status": "needs_confirmation", "body": "Demo Member Two public hobby page."},
    {"id": "m2-forum", "email": "member2@example.invalid", "source": "forum", "kind": "forum", "title": "Demo Member Two forum contact", "severity": "Medium", "category": "Contact info", "status": "Open", "body": "Demo Member Two: member2 [at] example.invalid"},
    {"id": "m3-news", "email": "member3@example.invalid", "source": "news", "kind": "news", "title": "Demo Member Three article", "severity": "Medium", "category": "Contact info", "status": "Open", "body": "Demo Member Three. Email member3 [at] example.invalid"},
]

BREACHES = {
    "member1@example.invalid": {"title": "Fake breach record for Demo Member One", "severity": "Critical", "category": "Breach", "status": "Open"},
    "member3@example.invalid": {"title": "Fake breach record for Demo Member Three", "severity": "Critical", "category": "Breach", "status": "Open"},
}

FAILURE_SOURCES = ("timeout", "http500", "quota", "malformed")
