from dodge.export import slug, title


def test_title_keeps_small_words_and_acronyms():
    assert title("LAW AND JUSTICE") == "Law and Justice"
    assert title("AYUSH") == "AYUSH"
    assert title("MICRO, SMALL AND MEDIUM ENTERPRISES") == "Micro, Small and Medium Enterprises"
    assert title("J.C. DIVAKAR REDDY") == "J.C. Divakar Reddy"


def test_slug():
    assert slug("Personnel, Public Grievances and Pensions") == "personnel-public-grievances-and-pensions"
