import { describe, expect, it } from "vitest";

import { formatActorLabel, formatTime, formatTimeRange } from "./format";

describe("formatTime", () => {
  it("uses the UI's English 12-hour form regardless of the host locale", () => {
    expect(formatTime("2026-07-12T04:25:00-04:00", "America/Toronto")).toBe("4:25 AM");
    expect(formatTime("2026-07-12T16:05:00-04:00", "America/Toronto")).toBe("4:05 PM");
    expect(formatTimeRange(
      "2026-07-12T04:25:00-04:00",
      "2026-07-12T05:00:00-04:00",
      "America/Toronto",
    )).toBe("4:25 AM–5:00 AM");
    expect(formatTimeRange("2026-07-12T04:25:00-04:00", undefined, "America/Toronto")).toBe("4:25 AM");
  });

  it("returns unparseable input unchanged", () => {
    expect(formatTime("not-a-date")).toBe("not-a-date");
  });
});

describe("formatActorLabel", () => {
  it.each([
    ["human", "Human"],
    ["agent_run", "AI run"],
    ["service", "Work Buddy"],
    ["system", "Work Buddy"],
  ])("formats canonical and legacy %s actors without exposing identity", (kind, label) => {
    const actorRef = JSON.stringify({
      schema: "wb.actor-ref/v1",
      kind,
      issuer_authority_id: "private-authority",
      subject: "private-subject",
      tenant_scope_id: "private-scope",
    });
    expect(formatActorLabel(actorRef)).toBe(label);
    expect(formatActorLabel(kind)).toBe(label);
  });

  it.each([
    null,
    undefined,
    "",
    "Owner",
    "You",
    "{malformed actor",
    '{"schema":"unknown","kind":"human"}',
    '{"schema":"wb.actor-ref/v1","kind":"unknown"}',
    '{"kind":"human"}',
    '["human"]',
    "42",
    "null",
    { schema: "wb.actor-ref/v1", kind: "human" },
  ])("uses a neutral label for unknown or malformed input %j", (value) => {
    expect(formatActorLabel(value)).toBe("Recorded actor");
  });
});
