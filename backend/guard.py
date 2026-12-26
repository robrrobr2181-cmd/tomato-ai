import re
PII=[("EMAIL",r"[\w.+-]+@[\w-]+\.[\w.-]+"),("PHONE",r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"),
     ("AADHAAR",r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"),("PAN",r"(?i)\b[A-Z]{5}\d{4}[A-Z]\b")]
HINDI_DIGITS=str.maketrans("०१२३४५६७८९","0123456789")
def redact(v):
    if isinstance(v,str):
        for name,p in PII:
            # match on a copy with ASCII digits (same length), then cut the same spans from the original
            for m in reversed(list(re.finditer(p,v.translate(HINDI_DIGITS)))):
                v=v[:m.start()]+f"[{name}]"+v[m.end():]
        return re.sub(r"(मेरा नाम\s+)(.+?)(?=\s+है|[।.,!?\n]|$)",r"\1[NAME]",v)
    if isinstance(v,list): return [redact(x) for x in v]
    if isinstance(v,dict): return {k:redact(x) for k,x in v.items()}
    return v
