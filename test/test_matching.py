from packages.core.matching import best_faq_match


def test_best_faq_match_basic():
    company = {
        "links": {},
        "faqs": [
            {"q": "Where is my order?", "a": "Track here"},
            {"q": "What are your hours?", "a": "9-5"},
        ],
        "patterns": [(r"(track|order)", "Track here")]
    }
    m = best_faq_match(company, "how do i track my order")
    assert m is not None
    assert "Track" in m.answer
    assert m.score > 0.7