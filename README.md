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

### Model Families

**End-to-end neural AEC**
- Models such as E2E-AEC, DeepVQE, Align-CRUSE, DTLN-aec, CAGCRN learn a direct mapping from microphone + reference to clean near-end speech.
- Many use cross-attention or learned soft alignment so they can tolerate unaligned inputs and avoid a separate TDE stage.
- Strong perceptual scores on AEC Challenge data; some (Align-CRUSE, DeepVQE) have been deployed in production conferencing.
- Typically higher parameter counts (hundreds of thousands to several million) and require careful causal/streaming design for low latency.

**Hybrid linear + neural residual**
- Classical adaptive filter (or Neural Kalman) first removes the linear component (20–30 dB ERLE), then a compact neural post-filter suppresses residual nonlinear echo and noise.
- Examples: EchoFree (~278k params), various PFDKF + Bark-domain U-Net designs.
- Often preferred for edge devices and better double-talk stability because the linear stage preserves near-end speech with little distortion.

**Neural-assisted adaptive filters**
- See Neural Kalman variants below.

### DTLN-aec Architecture

DTLN-aec (Westhausen & Meyer, ICASSP 2021) adapts the Dual-Signal Transformation LSTM Network to AEC. It uses two stacked separation cores:

1. **Frequency-domain core**: STFT (32 ms frame / 8 ms shift at 16 kHz) of microphone and far-end (loopback) reference. Normalized log-power spectra are concatenated and fed to a 2-layer LSTM + dense + sigmoid that predicts a magnitude mask. The mask is applied to the microphone magnitude; the original microphone phase is used for iSTFT reconstruction.
2. **Learned time-domain core**: A shared 1D-convolutional encoder produces a learned feature basis for the previous core’s output and the far-end signal. Another 2-layer LSTM predicts a mask in this domain; a decoder + overlap-add produces the final near-end estimate. This stage incorporates phase information that pure magnitude masking misses.

Variants exist with 128 / 256 / 512 LSTM units per layer (~1.8 M / 3.9 M / 10.4 M parameters). Pretrained TFLite models are available and run in real time (execution typically < 8 ms hop on modest CPUs). The model expects a far-end reference and was trained on mixed real/synthetic echo data with noise and reverberation; it placed 3rd in the AEC Challenge of its year.

### Neural Kalman Variants

Neural Kalman Filters (NKF / NeuralKalman) keep the classical frequency-domain adaptive Kalman filter (FDKF) structure but replace hand-tuned covariance / stepsize estimation with a tiny DNN (often ~5k parameters, RTF ≈ 0.09). The network can:
- Directly predict the Kalman gain per frequency bin
- Estimate process and observation noise covariances
- Model mild nonlinear loudspeaker distortion of the far-end reference

They typically retain strong double-talk near-end speech preservation while improving reconvergence after echo-path changes. They still require a reference signal and usually some form of delay compensation.

Questions to explore:
- In a Twilio Media Streams bridge, what clean far-end reference signal do you actually possess for a DTLN-aec-style model (or any of the other deep learning AEC models)?
- How would the 16 kHz / 32 ms frame assumption of DTLN-aec map onto Twilio’s µ-law 8 kHz media, and what resampling and delay alignment would be required?
- Given that DTLN-aec still needs an explicit or reasonably aligned reference, under what conditions would its dual-domain masking approach be preferable to a Neural Kalman + residual suppressor or to simple mark-gated VAD for speakerphone residual echo?
- What residual nonlinear echo (speaker clipping, codec) would still remain after DTLN-aec on a typical PSTN speakerphone call, and would that be enough to cause false barge-in in the Realtime session?
- When would simply gating the Realtime VAD during confirmed playback (via marks) be sufficient versus inserting a full neural AEC stage like DTLN-aec?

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
