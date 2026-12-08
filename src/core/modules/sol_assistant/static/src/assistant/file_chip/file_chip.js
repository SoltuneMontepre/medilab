import { Component, t, useProps } from "@odoo/owl";

import { fileIcon, fileSize } from "../files";

// A file that is not an image, as a chip: its type's icon, its name and its size, which opens a stored file, and a
// button that takes it off a message not sent yet.
export class FileChip extends Component {
  static template = "sol_assistant.FileChip";
  props = useProps({
    file: t.object(),
    remove: t.function().optional(),
    title: t.string().optional(""),
  });

  get file() {
    return this.props.file;
  }

  get icon() {
    return fileIcon(this.file);
  }

  get size() {
    return fileSize(this.file);
  }

  get href() {
    return this.file.id ? `/web/content/${this.file.id}?download=true` : "";
  }
}
