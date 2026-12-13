import type { HandoverRecord, PackagingType } from "../api";

/** The demo draft handover record: one cabbage handed over short by Trần Văn Bình, which demo.sample_delivery_staff
 * have the customer sign. */
export function draftRecord(values: Partial<HandoverRecord> = {}): HandoverRecord {
  return {
    id: 12,
    code: "BBGN.2026.0004",
    request: "YC.2026.0007",
    handed_over_at: "2026-11-17T02:00:00+00:00",
    handed_over_by: "Trần Văn Bình",
    status: "draft",
    signed_at: null,
    received_by: "Lê Thị Lan",
    signed_device: "",
    samples: [
      {
        sample_id: 51,
        code: "PTN.2026.0051",
        sample_type: "Bắp cải",
        customer_sample_name: "Bắp cải lô A",
        expected_count: 1,
        actual_count: 1,
        expected_sampling: [{ container_type: "Túi PE", amount: 500, unit: "g" }],
        physical_state: "Rắn",
        physical_state_code: "solid",
        packaging_type: "Bịch",
        packaging_type_id: 3,
        condition: "Không đủ",
        condition_code: "insufficient",
        condition_note: "Below the minimum amount for the sample type.",
      },
    ],
    can_record: true,
    can_sign: true,
    corrected_record: null,
    can_correct: false,
    ...values,
  };
}

/** The record once the customer signed it on the phone: it is only shown. */
export function signedRecord(values: Partial<HandoverRecord> = {}): HandoverRecord {
  return draftRecord({
    status: "signed",
    signed_at: "2026-11-17T02:10:00+00:00",
    signed_device: "Pixel 8",
    can_record: false,
    can_sign: false,
    ...values,
  });
}

/** The packaging types MediLab ships, as the list staff choose from names them in Vietnamese. */
export function packagingTypes(): { packaging_types: PackagingType[] } {
  return {
    packaging_types: [
      { id: 1, name: "Chai" },
      { id: 2, name: "Lọ" },
      { id: 3, name: "Bịch" },
      { id: 4, name: "Hộp" },
      { id: 5, name: "Khác" },
    ],
  };
}