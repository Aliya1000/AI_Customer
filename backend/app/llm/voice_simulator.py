"""
Voice & Audio Customer Simulator Module.
Provides WebRTC/STT/TTS orchestration for phone-call coaching simulations.
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel


class AudioTurnRequest(BaseModel):
    session_id: str
    audio_base64: str
    sample_rate: int = 16000
    format: str = "wav"


class AudioTurnResponse(BaseModel):
    session_id: str
    transcribed_text: str
    response_text: str
    audio_base64_reply: Optional[str] = None
    customer_tone: str
    latency_ms: int


class VoiceSimulatorEngine:
    def __init__(self, voice_persona: str = "alloy"):
        self.voice_persona = voice_persona

    def speech_to_text(self, audio_bytes: bytes) -> str:
        """Voice transcription is unavailable until an STT provider is configured."""
        raise RuntimeError("Voice transcription is not implemented; configure an STT provider")

    def text_to_speech(self, text: str, persona: str = "Angry") -> bytes:
        """Speech synthesis is unavailable until a TTS provider is configured."""
        raise RuntimeError("Speech synthesis is not implemented; configure a TTS provider")

    def process_turn(self, session_id: str, audio_bytes: bytes, persona: str = "Patient") -> AudioTurnResponse:
        raise RuntimeError("Voice turns are not implemented; configure STT, LLM, and TTS providers")
