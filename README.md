# AI Phone Answering Service

An AI-powered receptionist for Unique Perspective 8 using a lower-latency real-time streaming setup.

## Why Real-Time Streaming?

Choosing Twilio Media Streams + OpenAI Realtime API means:
- Bidirectional audio over WebSockets for natural turn-taking
- Support for interruption (barge-in)
- Lower perceived latency than record-then-respond pipelines

## Architecture Questions

- How will the bridge handle audio format conversion (Twilio µ-law 8kHz ↔ OpenAI expectations)?
- What system prompt and tools best represent Unique Perspective 8's knowledge of BC minerals and jewelry?
- When should the AI escalate to a human, and how is that signaled during a live stream?
- How do we manage session state and concurrent calls?

## Proposed Stack

- **Telephony**: Twilio Programmable Voice + Media Streams
- **AI**: OpenAI Realtime API
- **Backend**: FastAPI with WebSocket endpoints
- **Deployment**: Public HTTPS endpoint (ngrok for local, Vercel or similar for prod)

## Next Steps to Explore

1. Configure Twilio webhook to `/incoming-call` which returns TwiML with `<Connect><Stream>`.
2. Implement the `/media-stream` WebSocket that bridges Twilio ↔ OpenAI.
3. Define session instructions and any function tools.
4. Test interruption handling and multi-turn conversation.

See `app/main.py` for the evolving skeleton.
