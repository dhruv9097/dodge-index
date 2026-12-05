from bs4 import BeautifulSoup

from dodge.parties import similarity, table_rows


def test_name_matching_accepts_spelling_variants():
    for a, b in [("NAGARAJAN P.", "P. Nagarajan"), ("Shrirang Appa Barne", "Shrirang Barne"),
                 ("VIJAY KUMAR S.R.", "S. R. Vijayakumar"), ("SUDHEER GUPTA", "Sudhir Gupta"),
                 ("HEMAMALINI", "Hema Malini"), ("DODDAALAHALLI KEMPEGOWDA SURESH", "D. K. Suresh"),
                 ("Shri Navaskani K", "K. Navaskani"), ("Dr. D Ravi Kumar", "Durai Ravikumar")]:
        assert similarity(a, b) >= 0.75, (a, b)


def test_name_matching_rejects_different_people():
    for a, b in [("V. SATHYABAMA", "V. S. Ugrappa"), ("K. MARAGATHAM", "M. K. Raghavan"),
                 ("R. PARTHIPAN", "Partha Pratim Roy"), ("RAJESHBHAI NARANBHAI CHUDASAMA", "Ramesh Bais"),
                 ("BHAVANA GAWALI (PATIL)", "B. B. Patil"), ("Shri Sunil Kumar", "Rani Srikumar"),
                 ("Ranjeetsingh Naik Nimbalkar", "Rajveer Singh")]:
        assert similarity(a, b) < 0.75, (a, b)


def test_table_rows_expands_rowspan_and_colspan():
    html = """<table><tr><th>No.</th><th>Name</th><th colspan=2>Party</th></tr>
    <tr><td>1</td><td>A</td><td></td><td rowspan=2>BJP</td></tr>
    <tr><td>2</td><td>B</td><td></td></tr></table>"""
    rows = table_rows(BeautifulSoup(html, "html.parser").find("table"))
    assert rows == [["No.", "Name", "Party", "Party"], ["1", "A", "", "BJP"], ["2", "B", "", "BJP"]]
