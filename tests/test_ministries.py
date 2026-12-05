from dodge.ministries import MERGED, RENAMED, clean, standard


def test_clean_fixes_spacing_and_case():
    assert clean("environment,  forests and climate change ") == "ENVIRONMENT, FORESTS AND CLIMATE CHANGE"
    assert clean("MICRO,SMALL AND MEDIUM ENTERPRISES") == "MICRO, SMALL AND MEDIUM ENTERPRISES"
    assert clean(None) is None


def test_renames_and_mergers_map_to_current_names():
    assert standard("HUMAN RESOURCE DEVELOPMENT") == "EDUCATION"
    assert standard("ENVIRONMENT,  FORESTS AND CLIMATE CHANGE") == "ENVIRONMENT, FOREST AND CLIMATE CHANGE"
    assert standard("URBAN DEVELOPMENT") == standard("HOUSING AND URBAN  POVERTY ALLEVIATION") == "HOUSING AND URBAN AFFAIRS"
    assert standard("RAILWAYS") == "RAILWAYS"


def test_the_split_ministry_keeps_its_own_name():
    assert standard("COMMUNICATIONS AND INFORMATION TECHNOLOGY") == "COMMUNICATIONS AND INFORMATION TECHNOLOGY"


def test_targets_are_final_names():
    targets = set(RENAMED.values()) | set(MERGED.values())
    assert all(standard(t) == t for t in targets)
