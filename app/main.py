from fastapi import FastAPI, Request, Response
from twilio.twiml.voice_response import VoiceResponse
import os
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="AI Phone Answering Service")

@app.post("/voice")
async def handle_call(request: Request):
    """Webhook for incoming Twilio calls."""
    form = await request.form()
    # TODO: Extract speech or recording, send to LLM, generate response
    response = VoiceResponse()
    response.say("Hello from Unique Perspective 8. How can I help you with BC minerals or jewelry today?")
    response.record(max_length=30, action="/process_speech")
    return Response(content=str(response), media_type="application/xml")

@app.post("/process_speech")
async def process_speech(request: Request):
    """Process recorded speech (placeholder)."""
    # In production: get transcription, call OpenAI, respond with TwiML
    response = VoiceResponse()
    response.say("Thank you. I am still learning. Please call back later.")
    response.hangup()
    return Response(content=str(response), media_type="application/xml")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
