from backend.classifier import classify


def test_offline_fallback_classifies_combined_fields():
    result = classify("Asha Sharma can be reached at +91 98765 43210", "Asha Sharma", use_spacy=False)
    assert result.severity == "High"
    assert result.confidence > 0
    assert "phone" in result.fields


def test_offline_fallback_detects_sensitive_ids():
    assert classify("PAN ABCDE1234F", use_spacy=False).severity == "Critical"
    assert classify("DOB: 14/08/2004 at 42 Elm Street", use_spacy=False).severity == "Critical"
