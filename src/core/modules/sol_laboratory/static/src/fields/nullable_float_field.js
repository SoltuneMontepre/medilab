import { t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { FloatField, floatField, floatFieldProps } from "@web/views/fields/float/float_field";
import { formatFloat } from "@web/views/fields/formatters";

// A number field that can be left empty: clearing it saves no value instead of zero. With the decimals_field option,
// it shows at least the decimals that field of the record holds, and every decimal typed beyond them.
export class NullableFloatField extends FloatField {
  props = useProps({ ...floatFieldProps, decimalsField: t.string().optional() });

  parse(value) {
    const parsed = value.trim() === "" ? false : super.parse(value);
    // The input hook reads an empty value and zero as the same value and drops a change from one to the other, so that
    // change is made here.
    const current = this.props.record.data[this.props.name];
    if ((parsed === 0 && current === false) || (parsed === false && current === 0)) {
      this.props.record.update({ [this.props.name]: parsed });
    }
    return parsed;
  }

  get formattedValue() {
    const decimals = this.props.decimalsField && this.props.record.data[this.props.decimalsField];
    if (typeof decimals !== "number" || (this.props.inputType === "number" && !this.props.readonly)) {
      return super.formattedValue;
    }
    return formatFloat(this.value, {
      digits: [16, Math.max(decimals, 6)],
      minDigits: decimals,
      trailingZeros: decimals > 0,
    });
  }
}

registry.category("fields").add("nullable_float", {
  ...floatField,
  component: NullableFloatField,
  extractProps(fieldInfo, dynamicInfo) {
    return { ...floatField.extractProps(fieldInfo, dynamicInfo), decimalsField: fieldInfo.options.decimals_field };
  },
});
