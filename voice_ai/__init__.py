"""voice_ai — a full-duplex cascade voice layer.

mic → VAD (Silero) → ElevenLabs Scribe realtime → Gemini (streamed)
→ sentence chunking → ElevenLabs Flash TTS (streamed) → browser.

The mic is listened to the whole time the agent speaks; a barge-in gate
decides what counts as an interruption.
"""

from voice_ai.hooks import PassThrough, TurnHook, TurnPlan
from voice_ai.llm import Tool
from voice_ai.session import VoiceSession
from voice_ai.transport import BrowserTransport, Transport

__all__ = ["BrowserTransport", "PassThrough", "Tool", "Transport", "TurnHook", "TurnPlan", "VoiceSession"]
