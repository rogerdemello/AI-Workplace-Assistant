import { describe, expect, it } from "vitest";
import { languageLabel, mergeDictation, normalizeLanguage, speakableText, speechLocale } from "./chat-language";

describe("chat language helpers", () => {
  it("normalizes server values", () => {
    expect(normalizeLanguage("hi")).toBe("hi");
    expect(normalizeLanguage("HI-IN")).toBe("hi");
    expect(normalizeLanguage("klingon")).toBe("auto");
    expect(normalizeLanguage(null)).toBe("auto");
  });

  it("maps language to speech locale, falling back to the browser for auto", () => {
    expect(speechLocale("ta")).toBe("ta-IN");
    expect(speechLocale("auto", "de-DE")).toBe("de-DE");
    expect(speechLocale("auto", "")).toBe("en-US");
  });

  it("labels reply languages", () => {
    expect(languageLabel("fr")).toBe("French");
    expect(languageLabel("")).toBeNull();
    expect(languageLabel("xx")).toBe("xx");
  });

  it("merges dictation into existing text", () => {
    expect(mergeDictation("", " hello ")).toBe("hello");
    expect(mergeDictation("I need ", "leave")).toBe("I need leave");
    expect(mergeDictation("keep", "")).toBe("keep");
  });

  it("makes text speakable", () => {
    expect(speakableText("**Hi** see https://x.io/a now")).toBe("Hi see link now");
  });
});
