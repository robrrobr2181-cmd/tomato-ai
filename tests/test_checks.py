import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/"backend"))
from checks import cache_parts,schema_error
def parts(q,**kw): return cache_parts({}, {"messages":[{"role":"user","content":q}],**kw})
def test_cache_rules():
    assert parts("Explain recursion")
    assert not parts("Where is my order")
    assert not parts("Explain recursion",stream=True)
    assert parts("Explain recursion",max_tokens=5)[0]!=parts("Explain recursion",max_tokens=9)[0]
def test_schema():
    s={"type":"object","required":["a"]}
    assert schema_error('{"a":1}',s) is None
    assert schema_error('{}',s) and schema_error('nope',s)
def test_fill():
    from checks import fill
    import pytest
    assert fill("Hi {{ name }}",{"name":"A"})=="Hi A"
    with pytest.raises(KeyError): fill("{{x}}",{})
