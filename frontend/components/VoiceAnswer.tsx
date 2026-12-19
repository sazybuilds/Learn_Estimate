"use client";

import { useEffect, useRef, useState } from "react";

type SpeechResult = { transcript: string; isFinal: boolean };
type SpeechEvent = Event & { resultIndex: number; results: ArrayLike<ArrayLike<SpeechResult>> };
type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRecognitionLike;
    webkitSpeechRecognition?: new () => SpeechRecognitionLike;
  }
}

type Props = {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
};

export default function VoiceAnswer({ value, onChange, disabled = false }: Props) {
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    if (disabled && listening) recognitionRef.current?.stop();
  }, [disabled, listening]);

  function toggleDictation() {
    if (listening) {
      recognitionRef.current?.stop();
      return;
    }
    const SpeechRecognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError("Voice dictation is not supported by this browser. You can type instead.");
      return;
    }
    setError("");
    const recognition = new SpeechRecognition();
    recognition.lang = navigator.language;
    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.onresult = event => {
      const transcript = Array.from(event.results)
        .slice(event.resultIndex)
        .filter(result => result[0]?.isFinal)
        .map(result => result[0].transcript.trim())
        .filter(Boolean)
        .join(" ");
      if (transcript) onChange([value.trim(), transcript].filter(Boolean).join(" "));
    };
    recognition.onerror = () => {
      setListening(false);
      setError("Voice dictation stopped unexpectedly. You can continue by typing.");
    };
    recognition.onend = () => setListening(false);
    recognitionRef.current = recognition;
    setListening(true);
    recognition.start();
  }

  return (
    <div>
      <label htmlFor="student-answer">Your explanation</label>
      <textarea
        id="student-answer"
        maxLength={5000}
        value={value}
        disabled={disabled}
        onChange={event => onChange(event.target.value)}
      />
      <button
        className="secondary-button"
        type="button"
        disabled={disabled}
        onClick={toggleDictation}
      >
        {listening ? "Stop dictation" : "Answer by voice"}
      </button>
      {listening && <span className="listening-status" role="status">Listening…</span>}
      <p className="why">Voice recognition handling depends on your browser. Typing is always available.</p>
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  );
}
