# AI Phone Answering Service

An AI-powered receptionist for Unique Perspective 8 that answers incoming calls about BC minerals, jewelry, and more.

## Architecture Questions to Consider

- What specific intents should the AI handle? (product inquiries, mineral ID, appointments, general info)
- How will we integrate speech-to-text and text-to-speech? (Twilio Media Streams + OpenAI Realtime, or ConversationRelay?)
- What business systems need tool access? (inventory, calendar, CRM)
- How do we handle human handoff or complex queries?

## Proposed Stack

- **Telephony**: Twilio Programmable Voice
- **AI**: OpenAI GPT (or Realtime API for low latency)
- **Backend**: FastAPI (Python) for webhooks and WebSocket handling
- **Deployment**: Vercel or similar

## Next Steps

1. Set up Twilio account and phone number.
2. Configure webhook URL.
3. Implement basic call handler.
4. Add LLM response generation.
5. Test with real calls.

See `app/` for starter code.
