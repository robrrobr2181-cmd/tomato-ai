import json,re,hashlib
from jsonschema.validators import validator_for
DYNAMIC=re.compile(r"(?i)\b(today|now|current|latest|tomorrow|yesterday|time|date|weather|price|i|me|my|our|order|account)\b|\[(EMAIL|PHONE|AADHAAR|PAN|NAME)\]|\d{4,}|मेरा|मेरी|मेरे|मुझे|आज|अभी|कल")
def cache_parts(body,out):
    """Return (context_hash, question), or None if the request must not be cached."""
    m=out["messages"]
    if out.get("stream") or out.get("tools") or any(x.get("role") not in("system","user") for x in m): return None
    if [x["role"] for x in m].count("user")!=1 or m[-1]["role"]!="user": return None
    q=m[-1].get("content")
    # the embedding model truncates long input, so long prompts are never cached
    if not isinstance(q,str) or len(q)>800 or DYNAMIC.search(q): return None
    ctx=json.dumps([body.get("model","auto"),m[:-1],{k:v for k,v in out.items() if k!="messages"},body.get("response_format")],sort_keys=True)
    return hashlib.sha256(ctx.encode()).hexdigest(),q
def check_schema(s):
    def refs(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if k in("$ref","$dynamicRef") and not str(x).startswith("#"): raise ValueError("remote refs not allowed")
                refs(x)
        elif isinstance(v,list):
            for x in v: refs(x)
    refs(s); validator_for(s).check_schema(s)
def schema_error(text,s):
    try:
        e=next(validator_for(s)(s).iter_errors(json.loads(text)),None)
        return e.message[:300] if e else None
    except Exception as ex: return f"invalid JSON ({type(ex).__name__})"
def fill(template,variables):
    """Replace {{name}} placeholders. Raises KeyError if one is missing."""
    return re.sub(r"\{\{\s*(\w+)\s*\}\}",lambda m:str(variables[m[1]]),template)
