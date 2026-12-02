import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

// Pixels from the bottom of the PDF that count as its end.
const END_MARGIN = 8;

// The draft handover record as the PDF that will be issued, shown to the customer before they sign. Reaching the end
// of the PDF, or a PDF that fits without scrolling, marks the record read to its end, which lets the customer sign.
export class HandoverRecordPreview extends Component {
  static template = "sol_laboratory.HandoverRecordPreview";
  props = useProps({ ...standardWidgetProps });

  get url() {
    const { record_id: record, preview_token: token } = this.props.record.data;
    // The token is in the path: the viewer reads its file address without a query of its own.
    const file = `/medilab/handover-records/${record.id}/preview/${token}`;
    return `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(file)}`;
  }

  async onLoad(event) {
    const viewer = event.target.contentWindow;
    const application = viewer?.PDFViewerApplication;
    if (!application) {
      return;
    }
    await application.initializedPromise;
    const container = viewer.document.getElementById("viewerContainer");
    const check = () => {
      if (application.pagesCount && container.scrollTop + container.clientHeight >= container.scrollHeight - END_MARGIN) {
        this.readToEnd();
      }
    };
    container.addEventListener("scroll", check, { passive: true });
    application.eventBus.on("pagesloaded", () => viewer.setTimeout(check, 100));
    check();
  }

  readToEnd() {
    if (!this.props.record.data.read_to_end) {
      this.props.record.update({ read_to_end: true });
    }
  }
}

registry.category("view_widgets").add("handover_record_preview", {
  component: HandoverRecordPreview,
  fieldDependencies: [
    { name: "record_id", type: "many2one", relation: "medilab.handover.record" },
    { name: "preview_token", type: "char" },
    { name: "read_to_end", type: "boolean", readonly: false },
  ],
});
