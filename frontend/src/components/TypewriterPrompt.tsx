import { useEffect, useState } from "react";

interface TypewriterPromptProps {
  phrases: readonly string[];
  typeMs?: number;
  deleteMs?: number;
  holdMs?: number;
  nextDelayMs?: number;
}

export function TypewriterPrompt({
  phrases,
  typeMs = 58,
  deleteMs = 32,
  holdMs = 2200,
  nextDelayMs = 320,
}: TypewriterPromptProps) {
  const [phraseIndex, setPhraseIndex] = useState(0);
  const [displayText, setDisplayText] = useState(phrases[0] ?? "");
  const [phase, setPhase] = useState<"holding" | "deleting" | "typing">(
    "holding"
  );
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (event: MediaQueryListEvent) => {
      setReducedMotion(event.matches);
      if (event.matches) {
        setPhraseIndex(0);
        setDisplayText(phrases[0] ?? "");
        setPhase("holding");
      }
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [phrases]);

  useEffect(() => {
    if (reducedMotion || phrases.length <= 1) return;

    const currentPhrase = phrases[phraseIndex] ?? "";
    let timeoutId: number;

    if (phase === "holding") {
      timeoutId = window.setTimeout(() => {
        setPhase("deleting");
      }, holdMs);
    } else if (phase === "deleting") {
      if (displayText.length > 0) {
        timeoutId = window.setTimeout(() => {
          setDisplayText((prev) => prev.slice(0, -1));
        }, deleteMs);
      } else {
        timeoutId = window.setTimeout(() => {
          setPhraseIndex((prev) => (prev + 1) % phrases.length);
          setPhase("typing");
        }, nextDelayMs);
      }
    } else {
      if (displayText.length < currentPhrase.length) {
        timeoutId = window.setTimeout(() => {
          setDisplayText(currentPhrase.slice(0, displayText.length + 1));
        }, typeMs);
      } else {
        setPhase("holding");
        return;
      }
    }

    return () => window.clearTimeout(timeoutId);
  }, [
    displayText,
    phase,
    phraseIndex,
    phrases,
    reducedMotion,
    typeMs,
    deleteMs,
    holdMs,
    nextDelayMs,
  ]);

  const isIdle = phase === "holding";

  return (
    <>
      <span aria-hidden="true">{displayText}</span>
      <span
        aria-hidden="true"
        className={`cursor-block ml-1.5 ${isIdle ? "cursor-blink" : ""}`}
      />
    </>
  );
}
