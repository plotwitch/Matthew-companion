import pytest
from voice import prepare_voice_text

@pytest.mark.parametrize(
    "input_text, expected_output",
    [
        # Standard text with no asterisks
        ("Hello, how are you?", "Hello, how are you?"),

        # Single asterisks
        ("I am *very* happy.", "I am very happy."),

        # Double asterisks
        ("This is **important**.", "This is important."),

        # Multiple emphasized words
        ("He was *not* just angry, he was **furious**.", "He was not just angry, he was furious."),

        # Unbalanced asterisks
        ("*Oops.", "Oops."),
        ("Oops*.", "Oops."),

        # Only asterisks
        ("***", ""),

        # Multiple spaces normalization
        ("Too   much   space.", "Too much space."),
        ("Spaces   with   *emphasis*.", "Spaces with emphasis."),

        # Surrounding whitespace gets stripped
        ("  Hello  ", "Hello"),
        ("  *Hello*  ", "Hello"),
    ]
)
def test_prepare_voice_text(input_text, expected_output):
    assert prepare_voice_text(input_text) == expected_output
