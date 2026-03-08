'use client';

import { useRef, useCallback, useState } from 'react';

export default function useAudio() {
  const audioCtxRef = useRef<AudioContext | null>(null);
  const [isMuted, setIsMuted] = useState(false);
  const queueRef = useRef<string[]>([]);
  const playingRef = useRef(false);

  const getAudioCtx = useCallback(() => {
    if (!audioCtxRef.current) {
      audioCtxRef.current = new (window.AudioContext || (window as any).webkitAudioContext)();
    }
    if (audioCtxRef.current.state === 'suspended') {
      audioCtxRef.current.resume().catch(() => {});
    }
    return audioCtxRef.current;
  }, []);

  // Try to play real audio, fallback to browser TTS
  const playNext = useCallback(async () => {
    if (playingRef.current || queueRef.current.length === 0) return;
    playingRef.current = true;

    const base64 = queueRef.current.shift()!;

    try {
      // Decode base64 to binary
      const binaryStr = atob(base64);

      // Check if it's mock audio (starts with "[MOCK AUDIO:")
      if (binaryStr.startsWith('[MOCK AUDIO:')) {
        // Mock audio — skip, the pa_announcement handler uses TTS
        playingRef.current = false;
        playNext();
        return;
      }

      const bytes = new Uint8Array(binaryStr.length);
      for (let i = 0; i < binaryStr.length; i++) {
        bytes[i] = binaryStr.charCodeAt(i);
      }

      const ctx = getAudioCtx();
      const audioBuffer = await ctx.decodeAudioData(bytes.buffer);
      const source = ctx.createBufferSource();
      source.buffer = audioBuffer;
      source.connect(ctx.destination);
      source.onended = () => {
        playingRef.current = false;
        playNext();
      };
      source.start();
    } catch {
      // Audio decode failed — silently skip
      playingRef.current = false;
      playNext();
    }
  }, [getAudioCtx]);

  const playAudioChunk = useCallback((base64: string) => {
    if (isMuted) return;
    queueRef.current.push(base64);
    playNext();
  }, [isMuted, playNext]);

  // Browser Speech Synthesis fallback for PA announcements
  const speakText = useCallback((text: string) => {
    if (isMuted) return;
    if (!('speechSynthesis' in window)) return;

    // Cancel any current speech to avoid overlap
    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 0.9;
    utterance.pitch = 0.8;
    utterance.volume = 0.8;

    // Try to pick a professional-sounding voice
    const voices = window.speechSynthesis.getVoices();
    const preferred = voices.find(v =>
      v.name.includes('Daniel') || v.name.includes('Samantha') ||
      v.name.includes('Google') || v.name.includes('English')
    );
    if (preferred) utterance.voice = preferred;

    window.speechSynthesis.speak(utterance);
  }, [isMuted]);

  const stopAll = useCallback(() => {
    window.speechSynthesis?.cancel();
    queueRef.current = [];
    playingRef.current = false;
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  const toggleMute = useCallback(() => {
    setIsMuted(prev => {
      if (!prev) {
        stopAll();
      }
      return !prev;
    });
  }, [stopAll]);

  return { playAudioChunk, speakText, isMuted, toggleMute, stopAll };
}
