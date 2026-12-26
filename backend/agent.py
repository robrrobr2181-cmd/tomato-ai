import json,re
def eligibility(o,window=7):
    if not o: return "not_found","No order has that ID"
    if o["refunded"]: return "ineligible","Already refunded"
    if o["status"]!="delivered": return "ineligible","Order is not delivered yet"
    if o["delivered_days"]>window: return "ineligible",f"Outside the {window}-day window"
    return "eligible",f"Delivered within {window} days"
def tool(name,desc): return {"type":"function","function":{"name":name,"description":desc,
    "parameters":{"type":"object","properties":{"order_id":{"type":"string"}},"required":["order_id"]}}}
TOOLS=[tool("lookup_order","Get order details"),tool("check_eligibility","Check the refund rules")]
SYSTEM=("You resolve refund requests. Use the tools; never invent order data. Ask for the order ID if missing. "
        "Follow check_eligibility exactly. You cannot issue refunds, so never say one was issued.")
async def run_agent(message,llm,lookup):
    msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":message}]
    history=[]; order_id=None; decision="needs_information"; reason="No order was checked"
    for _ in range(5):
        m=await llm(msgs,TOOLS)
        calls=m.get("tool_calls")
        if not calls:
            return {"order_id":order_id,"decision":decision,"reason":reason,"reply":m.get("content") or "","tool_history":history}
        msgs.append(m)
        for c in calls:
            name=c["function"]["name"]
            try: oid=str(json.loads(c["function"]["arguments"])["order_id"]).strip().upper()
            except Exception: oid=""
            if name not in("lookup_order","check_eligibility") or not re.fullmatch(r"ORD-\d+",oid):
                result={"error":"unknown tool or bad order_id"}
            else:
                o=await lookup(oid); order_id=oid
                # the decision always comes from code, never from the model
                decision,reason=eligibility(o)
                result=(o or {"error":"not found"}) if name=="lookup_order" else {"decision":decision,"reason":reason}
            history.append({"tool":name,"order_id":oid,"result":result})
            msgs.append({"role":"tool","tool_call_id":c["id"],"content":json.dumps(result)})
    return {"order_id":order_id,"decision":decision,"reason":reason,"reply":"Please contact support to finish this request.","tool_history":history}
