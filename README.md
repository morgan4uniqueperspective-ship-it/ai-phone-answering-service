# AI Phone Answering Service

An AI-powered receptionist for Unique Perspective 8 using a lower-latency real-time streaming setup.

## Why Real-Time Streaming?

Choosing Twilio Media Streams + OpenAI Realtime API means:
- Bidirectional audio over WebSockets for natural turn-taking
- Support for interruption (barge-in)
- Lower perceived latency than record-then-respond pipelines

## Twilio Media Buffering

Twilio buffers every outbound `media` message and plays them in order. The model generates audio faster than real time, so the buffer can grow and add seconds of latency before the caller hears the end of a response.

Questions to explore:
- Why does the buffer make a simple timestamp difference inaccurate for `audio_end_ms`?
- What happens if the buffer exceeds ~10 minutes (Twilio discards further media)?
- How do marks + clear together let you both flush the buffer and know exactly what was played?

## Deep Learning Echo Cancelers

Traditional adaptive filters (NLMS, Kalman, etc.) estimate a linear echo path. Speakerphone residual echo on PSTN calls is often nonlinear (speaker distortion, codec effects). Recent work (2025-2026) explores:
- End-to-end neural AEC (e.g., streaming E2E-AEC models that skip explicit delay estimation)
- Hybrid linear + neural residual suppression
- Neural-assisted adaptive filters (Neural Kalman, learned step-size)

### Neural Kalman Variants

Neural Kalman Filters (NKF / NeuralKalman) keep the classical frequency-domain adaptive Kalman filter (FDKF) structure but replace hand-tuned covariance / stepsize estimation with a tiny DNN (often ~5k parameters, RTF ≈ 0.09). The network can:
- Directly predict the Kalman gain per frequency bin
- Estimate process and observation noise covariances
- Model mild nonlinear loudspeaker distortion of the far-end reference

They typically retain strong double-talk near-end speech preservation while improving reconvergence after echo-path changes. They still require a reference signal and usually some form of delay compensation.

Questions to explore:
- In a Twilio Media Streams bridge, what clean far-end reference signal do you actually possess for a neural AEC or NKF?
- How would delay alignment between the audio you sent and the residual that returns be handled without an explicit TDE stage?
- When would a lightweight Neural Kalman + residual suppressor be preferable to pure end-to-end models for real-time phone latency and double-talk preservation?
- Could gating VAD during known playback (using marks) reduce the need for full neural AEC in this architecture?
- Given that NKF remains linear at its core, what residual nonlinear echo (speaker clipping, codec) would still require a subsequent neural post-filter?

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

See `app/main.py` for the evolving skeleton (includes mark ledger and clear-on-speech-started).
