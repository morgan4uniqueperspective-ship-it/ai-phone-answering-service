from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse, Connect
import os
import json
import asyncio
import websockets
from dotenv import load_dotenv
from collections import deque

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
    connect.stream(url=f"wss://{request.url.hostname}/media-stream")
    response.append(connect)
    return Response(content=str(response), media_type="application/xml")

@app.websocket("/media-stream")
async def media_stream(websocket: WebSocket):
    """Bridge with mark-based played-audio tracking.
    
    Questions:
    - Why does a returned mark after clear mean the audio was *not* played?
    - How can you name marks so they encode cumulative milliseconds of audio sent?
    - What state must you keep yourself because Twilio does not distinguish played vs cleared marks?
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
                    "turn_detection": {"type": "server_vad", "interrupt_response": True}
                }
            }
            await openai_ws.send(json.dumps(session_update))

            stream_sid = None
            last_assistant_item = None
            # Ledger: marks waiting to be acknowledged, each carrying ms of audio they represent
            pending_marks = deque()  # list of (mark_name, cumulative_ms)
            cumulative_audio_ms = 0
            cleared = False  # True after we send clear, until next response starts

            async def twilio_to_openai():
                nonlocal stream_sid, cumulative_audio_ms, cleared
                async for message in websocket.iter_text():
                    data = json.loads(message)
                    event = data.get("event")

                    if event == "start":
                        stream_sid = data["start"]["streamSid"]

                    elif event == "media" and openai_ws.open:
                        await openai_ws.send(json.dumps({
                            "type": "input_audio_buffer.append",
                            "audio": data["media"]["payload"]
                        }))

                    elif event == "mark" and stream_sid:
                        # Twilio echoes the mark when the preceding media finished (or was cleared)
                        mark_name = data.get("mark", {}).get("name")
                        # If we recently sent clear, this mark is for unplayed audio
                        if cleared:
                            # Discard — caller never heard it
                            while pending_marks and pending_marks[0][0] == mark_name:
                                pending_marks.popleft()
                        else:
                            # Successfully played — advance the played-ms ledger
                            while pending_marks and pending_marks[0][0] == mark_name:
                                _, ms = pending_marks.popleft()
                                # cumulative_audio_ms already includes this chunk
                                pass  # in a real ledger you would confirm played_ms = ms

            async def openai_to_twilio():
                nonlocal last_assistant_item, cumulative_audio_ms, cleared
                async for message in openai_ws:
                    response = json.loads(message)
                    event_type = response.get("type")

                    if event_type == "response.created":
                        cumulative_audio_ms = 0
                        pending_marks.clear()
                        cleared = False

                    elif event_type == "response.audio.delta" and stream_sid:
                        last_assistant_item = response.get("item_id")
                        payload = response["delta"]
                        # Rough duration: µ-law 8 kHz is 8 bytes per ms
                        chunk_ms = len(payload) * 3 // 4 // 8  # base64 expansion approx
                        cumulative_audio_ms += max(chunk_ms, 1)

                        await websocket.send_json({
                            "event": "media",
                            "streamSid": stream_sid,
                            "media": {"payload": payload}
                        })
                        # Send a mark named with the cumulative ms so we can recover the offset later
                        mark_name = f"ms_{cumulative_audio_ms}"
                        pending_marks.append((mark_name, cumulative_audio_ms))
                        await websocket.send_json({
                            "event": "mark",
                            "streamSid": stream_sid,
                            "mark": {"name": mark_name}
                        })

                    elif event_type == "input_audio_buffer.speech_started" and stream_sid:
                        cleared = True
                        await websocket.send_json({
                            "event": "clear",
                            "streamSid": stream_sid
                        })
                        # Use the last confirmed played mark (or estimate) for truncate
                        played_ms = pending_marks[0][1] if pending_marks else cumulative_audio_ms
                        if last_assistant_item:
                            await openai_ws.send(json.dumps({
                                "type": "conversation.item.truncate",
                                "item_id": last_assistant_item,
                                "content_index": 0,
                                "audio_end_ms": max(0, played_ms)
                            }))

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
