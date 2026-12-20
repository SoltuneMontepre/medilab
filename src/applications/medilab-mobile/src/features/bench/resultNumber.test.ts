import { parseNumber, typedNumber } from "./resultNumber";

describe("typedNumber", () => {
  it("shows a value with the decimals it was entered with", () => {
    expect(typedNumber(0.01, 3)).toBe("0.010");
    expect(typedNumber(0, 2)).toBe("0.00");
  });

  it("never shows fewer decimals than the value holds", () => {
    expect(typedNumber(0.0095, 3)).toBe("0.0095");
  });

  it("keeps a value JavaScript writes with an exponent", () => {
    expect(typedNumber(0.000000123, 6)).toBe("0.000000123");
    expect(typedNumber(0.00000015, 7)).toBe("0.00000015");
  });

  it("gives back the same value when the shown number is saved unchanged", () => {
    for (const [value, decimals] of [
      [0.000000123, 6],
      [0.0095, 3],
      [12, 0],
    ]) {
      expect(parseNumber(typedNumber(value, decimals))?.value).toBe(value);
    }
  });
});

describe("parseNumber", () => {
  it("reads a comma or a point as the decimal mark and counts the decimals typed", () => {
    expect(parseNumber("0,010")).toEqual({ value: 0.01, decimals: 3 });
    expect(parseNumber("12")).toEqual({ value: 12, decimals: 0 });
  });

  it("refuses what is not a number", () => {
    expect(parseNumber("<0.05")).toBeNull();
    expect(parseNumber("")).toBeNull();
  });
});
