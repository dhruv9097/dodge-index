from dodge.phrases import match


def test_being_collected_across_line_breaks():
    text = "(a) to (c): The information is being\ncollected and will be laid on the Table of the House."
    assert match(text) == ["being_collected"]


def test_state_subject():
    assert "state_subject" in match("Police and Public Order is a State subject under the Constitution.")


def test_not_maintained_centrally():
    assert "not_maintained_centrally" in match("Such data is not maintained centrally.")
    assert "not_maintained_centrally" in match("No such data is maintained centrally by the Ministry.")


def test_does_not_arise():
    assert "does_not_arise" in match("(d) Does not arise.")
    assert "does_not_arise" in match("The question does not arise.")


def test_direct_answer_has_no_flags():
    text = "(a) Yes, Sir. A total of 1,284 km of highways were completed in 2024-25, as per Annexure-I."
    assert match(text) == []


def test_empty():
    assert match(None) == []
    assert match("") == []
