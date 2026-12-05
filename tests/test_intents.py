"""
Tests for Intent Classification module.
Verifies keyword recognition for all 7 intents.
"""
from app.intents import classify_intent


def test_intent_classification():
    test_cases = [
        ("Hi there, good morning!", "greeting"),
        ("Hello, who are you?", "greeting"),
        ("How many annual leave days do I get per year?", "leave"),
        ("I feel unwell, what is the sick leave policy?", "leave"),
        ("What are the core working hours and remote work rules?", "policy"),
        ("Is there a strict dress code on Fridays?", "policy"),
        ("What are the 3 interview stages in the hiring process?", "recruitment"),
        ("How do I submit my CV and portfolio for application?", "application"),
        ("What documents do I need to submit on my first day of onboarding?", "onboarding"),
        ("What is the distance between Earth and Mars?", "out_of_scope")
    ]

    for query, expected_intent in test_cases:
        actual_intent = classify_intent(query)
        assert actual_intent == expected_intent, (
            f"Query: '{query}' -> Expected '{expected_intent}', got '{actual_intent}'"
        )


def test_topic_beats_short_greeting():
    assert classify_intent("hey, leave policy?") == "leave"
    assert classify_intent("hi") == "greeting"


def test_greeting_followed_by_a_question_is_not_a_greeting():
    # Found by the second held-out set: these received only the welcome message.
    assert classify_intent("Hi, what ID do you need from me before my start date?") != "greeting"
    assert classify_intent("Hi, how many leaves do I have left?") != "greeting"
    assert classify_intent("Good morning, how do I claim medical expenses?") != "greeting"
    # Still greetings: little is said besides the greeting.
    for message in ("Hello there!", "hey, how are you?", "Assalam o alaikum", "what can you do?"):
        assert classify_intent(message) == "greeting", message
