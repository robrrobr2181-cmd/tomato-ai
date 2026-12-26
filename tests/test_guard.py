import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/"backend"))
from guard import redact
def test_redaction():
    out=redact("a@b.com +91 9876543210 1234 5678 9012 ABCDE1234F")
    assert out=="[EMAIL] [PHONE] [AADHAAR] [PAN]"
def test_hindi_pii():
    assert redact("मेरा नाम राहुल शर्मा है, फोन ९८७६५४३२१०")=="मेरा नाम [NAME] है, फोन [PHONE]"
