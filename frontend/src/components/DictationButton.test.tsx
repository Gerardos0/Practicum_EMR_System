import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DictationButton, { OS_DICTATION_HELP } from "./DictationButton";

afterEach(() => {
  cleanup();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  delete (window as any).webkitSpeechRecognition;
});

describe("DictationButton", () => {
  it("explains OS dictation when the browser has no speech recognition", () => {
    render(<DictationButton label="Subjective" onText={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "How to dictate into Subjective" }));
    expect(screen.getByRole("status").textContent).toBe(OS_DICTATION_HELP);
  });

  it("starts recognition and passes final results through when supported", () => {
    const start = vi.fn();
    let instance: { onresult?: (e: unknown) => void } = {};
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (window as any).webkitSpeechRecognition = class {
      constructor() { instance = this as typeof instance; }
      start = start;
      stop = vi.fn();
    };
    const onText = vi.fn();
    render(<DictationButton label="Plan" onText={onText} />);
    fireEvent.click(screen.getByRole("button", { name: "Dictate into Plan" }));
    expect(start).toHaveBeenCalled();
    const result = Object.assign([{ transcript: " recheck BMP in a week " }], { isFinal: true });
    instance.onresult?.({ resultIndex: 0, results: [result] });
    expect(onText).toHaveBeenCalledWith("recheck BMP in a week");
  });
});
