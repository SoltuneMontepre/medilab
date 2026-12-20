import { limitText, suggestKind } from "./resultKind";

describe("suggestKind", () => {
  it("suggests not detected below the LOD, below the LOQ under the LOQ, and a measured value otherwise", () => {
    expect(suggestKind(0.0005, 0.001, 0.003)).toBe("not_detected");
    expect(suggestKind(0.002, 0.001, 0.003)).toBe("below_loq");
    expect(suggestKind(0.003, 0.001, 0.003)).toBe("measured");
  });

  it("suggests only below the LOQ without an LOD, and a measured value without either", () => {
    expect(suggestKind(0.0001, null, 0.003)).toBe("below_loq");
    expect(suggestKind(0.0001, null, null)).toBe("measured");
  });
});

describe("limitText", () => {
  it("writes the limit with the decimals it has, its unit and the locale's decimal mark", () => {
    expect(limitText(3, "µg/L", "vi")).toBe("3 µg/L");
    expect(limitText(0.05, "mg/L", "vi")).toBe("0,05 mg/L");
    expect(limitText(0.05, "mg/L", "en")).toBe("0.05 mg/L");
    expect(limitText(1e-7, "", "en")).toBe("0.0000001");
    expect(limitText(1e-16, "mg/L", "en")).toBe("0.0000000000000001 mg/L");
  });
});
