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
    """Bridge Twilio Media Stream ↔ OpenAI Realtime API with barge-in support.
    
    Core interruption questions:
    - When OpenAI emits input_audio_buffer.speech_started, how quickly can we stop playback?
    - Why must we send Twilio 'clear' even if the model already cancelled its response?
    - How do we compute audio_end_ms so the conversation history matches what the caller actually heard?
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
            session_update = {
                "type": "session.update",
                "session": {
                    "instructions": SYSTEM_MESSAGE,
                    "voice": "alloy",
                    "input_audio_format": "g711_ulaw",
                    "output_audio_format": "g711_ulaw",
                    "turn_detection": {
                        "type": "server_vad",
                        "interrupt_response": True  # default; model cancels on speech start
                    }
                }
            }
            await openai_ws.send(json.dumps(session_update))

            stream_sid = None
            last_assistant_item = None
            response_start_timestamp = None
            latest_media_timestamp = 0

            async def twilio_to_openai():
                nonlocal stream_sid, latest_media_timestamp
                async for message in websocket.iter_text():
                    data = json.loads(message)
                    if data.get("event") == "start":
                        stream_sid = data["start"]["streamSid"]
                    elif data.get("event") == "media" and openai_ws.open:
                        latest_media_timestamp = int(data["media"].get("timestamp", 0))
                        await openai_ws.send(json.dumps({
                            "type": "input_audio_buffer.append",
                            "audio": data["media"]["payload"]
                        }))
                    # TODO: Track Twilio mark events to know what was actually played

            async def openai_to_twilio():
                nonlocal last_assistant_item, response_start_timestamp
                async for message in openai_ws:
                    response = json.loads(message)
                    event_type = response.get("type")

                    if event_type == "response.created":
                        # Track start of a new assistant response for truncation math
                        response_start_timestamp = latest_media_timestamp

                    elif event_type == "response.audio.delta" and stream_sid:
                        last_assistant_item = response.get("item_id")
                        await websocket.send_json({
                            "event": "media",
                            "streamSid": stream_sid,
                            "media": {"payload": response["delta"]}
                        })
                        # Optional: send a mark after chunks so Twilio confirms playback

                    elif event_type == "input_audio_buffer.speech_started" and stream_sid:
                        # Barge-in detected — clear Twilio buffer immediately
                        await websocket.send_json({
                            "event": "clear",
                            "streamSid": stream_sid
                        })
                        # Truncate the assistant item so history matches what was heard
                        if last_assistant_item and response_start_timestamp is not None:
                            elapsed_ms = latest_media_timestamp - response_start_timestamp
                            await openai_ws.send(json.dumps({
                                "type": "conversation.item.truncate",
                                "item_id": last_assistant_item,
                                "content_index": 0,
                                "audio_end_ms": max(0, elapsed_ms)
                            }))
                        # Note: with interrupt_response=True the model may already have cancelled;
                        # response.cancel is often unnecessary but safe to send if needed.

                    # TODO: Handle response.done, transcripts, function calls, errors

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
