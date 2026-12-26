from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse, Connect
import os
import json
import asyncio
import websockets
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="AI Phone Answering Service – Realtime")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
SYSTEM_MESSAGE = """You are the AI receptionist for Unique Perspective 8. 
Help callers with BC minerals, handcrafted jewelry, and related inquiries. 
Be warm, concise, and accurate. Escalate complex orders or claims to a human when needed."""

@app.post("/incoming-call")
async def incoming_call(request: Request):
    """Return TwiML that starts a Media Stream."""
    response = VoiceResponse()
    response.say("Connecting you to Unique Perspective 8.")
    connect = Connect()
    # TODO: What public host will you use (ngrok, production URL)?
    connect.stream(url=f"wss://{request.url.hostname}/media-stream")
    response.append(connect)
    return Response(content=str(response), media_type="application/xml")

@app.websocket("/media-stream")
async def media_stream(websocket: WebSocket):
    """Bridge Twilio Media Stream ↔ OpenAI Realtime API.
    
    Questions to explore while implementing:
    - How do you detect and handle barge-in / interruption?
    - Which audio format (pcmu) keeps latency lowest?
    - When should you inject tool calls (inventory lookup, calendar)?
    """
    await websocket.accept()
    if not OPENAI_API_KEY:
        await websocket.close(code=1008)
        return

    openai_url = "wss://api.openai.com/v1/realtime?model=gpt-realtime"
    try:
        async with websockets.connect(
            openai_url,
            additional_headers={"Authorization": f"Bearer {OPENAI_API_KEY}"}
        ) as openai_ws:
            # Send session configuration
            session_update = {
                "type": "session.update",
                "session": {
                    "instructions": SYSTEM_MESSAGE,
                    "voice": "alloy",
                    "input_audio_format": "g711_ulaw",
                    "output_audio_format": "g711_ulaw",
                    "turn_detection": {"type": "server_vad"}
                }
            }
            await openai_ws.send(json.dumps(session_update))

            stream_sid = None

            async def twilio_to_openai():
                nonlocal stream_sid
                async for message in websocket.iter_text():
                    data = json.loads(message)
                    if data.get("event") == "start":
                        stream_sid = data["start"]["streamSid"]
                    elif data.get("event") == "media" and openai_ws.open:
                        # Forward audio payload to OpenAI
                        await openai_ws.send(json.dumps({
                            "type": "input_audio_buffer.append",
                            "audio": data["media"]["payload"]
                        }))

            async def openai_to_twilio():
                async for message in openai_ws:
                    response = json.loads(message)
                    if response.get("type") == "response.audio.delta" and stream_sid:
                        await websocket.send_json({
                            "event": "media",
                            "streamSid": stream_sid,
                            "media": {"payload": response["delta"]}
                        })
                    # TODO: Handle other events (transcripts, function calls, interruptions)

            await asyncio.gather(twilio_to_openai(), openai_to_twilio())
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"Stream error: {e}")
    finally:
        await websocket.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
