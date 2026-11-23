// Phase 2 only: canned replies so the UI can be tested with no backend.
// In Phase 3/4 this file is replaced by real calls to the FastAPI backend.

const REPLIES = {
  greeting: `Archon online. All systems nominal.

I'm running in **simulation mode** right now, so my replies are canned. Once the backend is connected, I'll answer from **your own documents**.

Try asking how RAG works.`,

  rag: `**Retrieval-Augmented Generation** in four steps:

1. **Ingest**: your documents are split into small chunks.
2. **Embed**: each chunk becomes a vector that captures its meaning.
3. **Retrieve**: your question is embedded too, and the closest chunks are fetched.
4. **Generate**: the model answers using only those chunks as context.

The model never needs to be retrained. It just reads the right passages at question time.`,

  vector: `A vector database stores meaning as numbers.

- Similar text lands close together in vector space
- Search means "find the nearest vectors", not keyword matching
- **ChromaDB** will do this job here, persisting to disk locally

\`\`\`python
results = collection.query(
    query_embeddings=[question_vector],
    n_results=4,
)
\`\`\``,

  code: `Here's the shape of the chat endpoint we'll build in Phase 3:

\`\`\`python
@app.post("/api/chat")
async def chat(req: ChatRequest):
    context = retrieve(req.message)
    return StreamingResponse(generate(req, context))
\`\`\`

The frontend will read that stream token by token, exactly as this simulated one does.`,

  fallback: `Message received. This is a **simulated reply**, because the backend isn't connected yet.

What's already real in this interface:

- Streaming text with a live cursor
- Multiple conversations, saved in your browser
- Stop, copy and clear controls

Next, we wire this to FastAPI and Gemini.`,
}

export function pickReply(input) {
  const q = input.toLowerCase()
  if (/^(hi|hello|hey|yo)\b/.test(q.trim())) return REPLIES.greeting
  if (/\b(rag|retriev|augment)/.test(q)) return REPLIES.rag
  if (/\b(vector|chroma|embedding|database)/.test(q)) return REPLIES.vector
  if (/\b(code|endpoint|api|fastapi|python)/.test(q)) return REPLIES.code
  return REPLIES.fallback
}
