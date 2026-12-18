import { smartcaLink } from "./smartca";

describe("smartcaLink", () => {
  it("names the transaction and the client as VNPT's deeplink SDK does, encoded", () => {
    expect(smartcaLink({ tran_code: "a&b=c", client_id: "id 1", expires_at: "2026-12-19T03:05:00Z" })).toBe(
      "vnptsmartca://smartca.vnpt.vn/?action=getTransactionDetail&tranId=a%26b%3Dc&clientId=id%201",
    );
  });
});
