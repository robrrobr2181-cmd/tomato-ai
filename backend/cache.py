import os,json,asyncio,functools
@functools.lru_cache
def model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(os.environ.get("EMBEDDING_MODEL","all-MiniLM-L6-v2"))
async def embed(q):
    v=await asyncio.to_thread(lambda:model().encode(q,normalize_embeddings=True).tolist())
    return json.dumps(v)
async def lookup(db,team,ctx,vec):
    row=await db.fetchrow("""select response,1-(embedding operator(extensions.<=>) $3::text::extensions.vector) score
      from semantic_cache where team_id=$1 and context_hash=$2 and expires_at>now()
      order by embedding operator(extensions.<=>) $3::text::extensions.vector limit 1""",team,ctx,vec)
    if row and row["score"]>=float(os.environ.get("CACHE_THRESHOLD","0.93")): return json.loads(row["response"])
async def store(db,team,ctx,vec,data):
    await db.execute("""insert into semantic_cache(team_id,context_hash,embedding,response,expires_at)
      values($1,$2,$3::text::extensions.vector,$4::jsonb,now()+make_interval(secs=>$5))""",
      team,ctx,vec,json.dumps(data),float(os.environ.get("CACHE_TTL","3600")))
