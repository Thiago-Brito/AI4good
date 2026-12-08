import { useEffect, useRef, useState } from "react";

// Reconhecimento de fala do navegador (Web Speech API). No Chrome e no Edge o áudio vai para o serviço de
// reconhecimento do navegador (precisa de internet); a tela avisa isso (VOICE_NOTICE). Sem a API, o botão some.
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult:
    | ((event: {
        results: ArrayLike<ArrayLike<{ transcript: string }>>;
      }) => void)
    | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type RecognitionClass = new () => Recognition;

export function speechRecognition(): RecognitionClass | null {
  const w = window as unknown as {
    SpeechRecognition?: RecognitionClass;
    webkitSpeechRecognition?: RecognitionClass;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export const VOICE_NOTICE =
  "Voz: o Chrome e o Edge enviam o áudio ao serviço de reconhecimento do navegador (precisa de internet). Toda edição falada pede confirmação antes de ser aplicada.";

const HINTS: Record<string, string> = {
  "not-allowed": "Permita o uso do microfone para este site.",
  "service-not-allowed": "Permita o uso do microfone para este site.",
  "no-speech": "Não ouvi nada. Tente de novo.",
  network: "Sem internet: o reconhecimento de voz do navegador não respondeu.",
  "language-not-supported": "Português não disponível neste navegador.",
  "audio-capture": "Nenhum microfone encontrado.",
};

function spoken(text: string): string {
  const t = text.trim().replace(/\s+/g, " ");
  return t ? t[0].toUpperCase() + t.slice(1) : "";
}

/** Botão de microfone: ouve uma fala em pt-BR e entrega o texto final. Some se o navegador não reconhece fala. */
export function VoiceButton({
  label,
  disabled,
  onText,
}: {
  label: string;
  disabled?: boolean;
  onText: (text: string) => void;
}) {
  const [listening, setListening] = useState(false);
  const [message, setMessage] = useState("");
  const active = useRef<Recognition | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const Recognizer = speechRecognition();
  if (!Recognizer) return null;
  const start = () => {
    const recognition = new Recognizer();
    recognition.lang = "pt-BR";
    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.onresult = (event) => {
      const text = spoken(event.results[0]?.[0]?.transcript ?? "");
      if (text) onText(text);
    };
    recognition.onerror = (event) =>
      setMessage(HINTS[event.error] ?? `Erro na voz: ${event.error}`);
    recognition.onend = () => {
      active.current = null;
      setListening(false);
    };
    active.current = recognition;
    setMessage("");
    setListening(true);
    recognition.start();
  };
  return (
    <span className="voice-button">
      <button
        type="button"
        aria-label={listening ? `Parar: ${label}` : label}
        aria-pressed={listening}
        disabled={disabled}
        onClick={() => (listening ? active.current?.stop() : start())}
      >
        {listening ? "■ Parar" : `🎤 ${label}`}
      </button>
      {listening && <small role="status">Ouvindo…</small>}
      {message && <small role="alert">{message}</small>}
    </span>
  );
}
