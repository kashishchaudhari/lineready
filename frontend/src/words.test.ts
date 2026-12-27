import { describe, expect, it } from "vitest";
import { ACTION, CAUSE, clock, floorMood, minutes, money, outOfTen, PROBLEM, shiftName } from "./words";

describe("words people see", () => {
  it("picks the right mood", () => {
    expect(floorMood(["green", "green"], false)).toEqual({ mood: "happy", text: "All good!" });
    expect(floorMood(["yellow", "green"], false).text).toBe("Watch 1 part");
    expect(floorMood(["red", "out", "yellow"], false).text).toBe("2 parts need help");
    expect(floorMood(["green"], true).text).toBe("Line stopped!");
  });
  it("shows time simply", () => {
    expect([minutes(-3), minutes(11.6), minutes(75), minutes(500)]).toEqual(["0 min", "12 min", "1 h +", "2 h +"]);
    expect([clock("2026-01-01A", 0), clock("2026-01-01B", 270), clock("2026-01-01C", 480)]).toEqual(["12:00 AM", "12:30 PM", "11:59 PM"]);
    expect(shiftName("2026-01-01C")).toBe("Evening");
  });
  it("shows money and chances", () => {
    expect(money(-1393.4)).toBe("$1,393");
    expect([outOfTen(0.74), outOfTen(-1), outOfTen(2)]).toEqual([7, 0, 10]);
  });
  it("keeps every label short", () => {
    for (const x of [...Object.values(CAUSE), ...Object.values(ACTION), ...Object.values(PROBLEM)]) expect(x.text.split(" ").length).toBeLessThanOrEqual(4);
  });
});
