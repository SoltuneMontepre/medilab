import { patch } from "@web/core/utils/patch";
import { BinaryField } from "@web/views/fields/binary/binary_field";

// Odoo prints the file name of a read-only binary field with no file, which is `false`; show nothing instead.
patch(BinaryField.prototype, {
  get fileName() {
    return super.fileName || "";
  },
});
