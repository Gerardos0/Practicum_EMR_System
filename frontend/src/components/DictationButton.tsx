import { useEffect, useRef, useState } from "react";
import { IconButton, Popover, Tooltip, Typography } from "@mui/material";
import MicNoneOutlined from "@mui/icons-material/MicNoneOutlined";
import MicOutlined from "@mui/icons-material/MicOutlined";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Recognition = any;

function getRecognitionCtor(): (new () => Recognition) | undefined {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const w = window as any;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

/** How to dictate with the computer's own speech tools, for browsers without speech recognition (e.g. Firefox). */
export const OS_DICTATION_HELP =
  "This browser can't dictate here. Click in the box and use your computer's dictation instead: " +
  "on Windows press Windows key + H; on a Mac press the Microphone key or Fn twice. " +
  "Chrome and Edge support the dictate button directly.";

const BLOCKED_HELP =
  "The microphone is blocked for this site. Allow it from the lock icon in the address bar, then try again.";

export default function DictationButton({ onText, label }: { onText: (text: string) => void; label: string }) {
  const [listening, setListening] = useState(false);
  const [help, setHelp] = useState<{ anchor: HTMLElement; text: string } | null>(null);
  const rec = useRef<Recognition>(null);
  const Ctor = getRecognitionCtor();

  useEffect(() => () => rec.current?.stop(), []);

  const toggle = (anchor: HTMLElement) => {
    if (!Ctor) {
      setHelp({ anchor, text: OS_DICTATION_HELP });
      return;
    }
    if (listening) {
      rec.current?.stop();
      return;
    }
    const r = new Ctor();
    r.lang = "en-US";
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) onText(e.results[i][0].transcript.trim());
      }
    };
    r.onend = () => setListening(false);
    r.onerror = (e: { error?: string }) => {
      setListening(false);
      if (e?.error === "not-allowed" || e?.error === "service-not-allowed") setHelp({ anchor, text: BLOCKED_HELP });
    };
    rec.current = r;
    r.start();
    setListening(true);
  };

  return (
    <>
      <Tooltip title={!Ctor ? "Dictation help" : listening ? "Stop dictation" : "Dictate"}>
        <IconButton
          size="small" onClick={(e) => toggle(e.currentTarget)} aria-pressed={Ctor ? listening : undefined}
          aria-label={!Ctor ? `How to dictate into ${label}` : listening ? `Stop dictating into ${label}` : `Dictate into ${label}`}
          color={listening ? "error" : "default"}
        >
          {listening ? <MicOutlined fontSize="small" /> : <MicNoneOutlined fontSize="small" />}
        </IconButton>
      </Tooltip>
      <Popover
        open={help != null}
        anchorEl={help?.anchor}
        onClose={() => setHelp(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
      >
        <Typography role="status" variant="body2" sx={{ p: 2, maxWidth: 320 }}>{help?.text}</Typography>
      </Popover>
    </>
  );
}
