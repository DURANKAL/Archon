"""A tiny fake OpenAI-compatible server for tests. Behaviour is chosen by the API key sent."""
import asyncio, json
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()
CALLS: list[str] = []


@app.post("/v1/chat/completions")
async def completions(req: Request):
    key = req.headers["authorization"].removeprefix("Bearer ").strip()
    body = await req.json()
    CALLS.append(key)
    if key.startswith("bad"):
        return JSONResponse({"error": {"message": "invalid key"}}, status_code=401)
    if key.startswith("limited"):
        return JSONResponse({"error": {"message": "rate limit"}}, status_code=429)
    headers = {"x-ratelimit-remaining-requests": "0" if key.startswith("empty") else "950",
               "x-ratelimit-remaining-tokens": "5000", "x-ratelimit-reset-requests": "2m30s"}

    async def gen():
        if key.startswith("slow"):
            await asyncio.sleep(3)
        for w in [f"answer-from-{key}", " ", "done"]:
            yield "data: " + json.dumps({"choices": [{"delta": {"content": w}}]}) + "\n\n"
        yield "data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 40, "completion_tokens": 7}}) + "\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream", headers=headers)
