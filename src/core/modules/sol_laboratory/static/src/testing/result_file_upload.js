import { Component, onWillStart, proxy, signal, useEffect, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatDateTime, deserializeDateTime } from "@web/core/l10n/dates";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

import { Sha256 } from "./sha256";

const RESULT_MODEL = "medilab.test.result";
const FILE_MODEL = "medilab.laboratory.file";
const KINDS = {
  image: ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"],
  pdf: ["pdf"],
  sheet: ["xls", "xlsx", "csv", "ods"],
  document: ["doc", "docx", "txt", "odt", "rtf"],
  archive: ["zip", "rar", "7z", "gz", "tar"],
};
const ICONS = { image: "image", pdf: "picture_as_pdf", sheet: "table_chart", document: "description", archive: "folder_zip", other: "draft" };
// Parts whose presigned addresses are asked for at once, so none expires before its part is put.
const PARTS_PER_REQUEST = 10;
// How often, and for how long, the form asks whether the server has stored the upload.
const POLL_MILLISECONDS = 1000;
const POLL_TRIES = 120;
const WAITING = ["prepared", "verifying"];

// A file browser of the sample's raw-data and result folders on a result's form, like a drive: folders, the files and
// subfolders inside them in a grid or a list, a viewer or a preview, downloads, linking files to the result, and uploads chosen or
// dropped. The browser hashes each file, puts its parts straight into the bucket through presigned addresses, and
// waits until the server stores it.
export class ResultFileUpload extends Component {
  static template = "sol_laboratory.ResultFileUpload";
  props = useProps({ ...standardWidgetProps });
  folderName = signal.ref();

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.notification = useService("notification");
    this.state = proxy({
      drive: { folders: [], files: [] },
      folderId: null,
      directory: [],
      view: "grid",
      query: "",
      naming: false,
      preview: null,
      dragging: false,
      busy: false,
      progress: "",
    });
    useEffect(() => this.folderName()?.focus());
    onWillStart(() => this.load());
  }

  async load() {
    this.state.drive = await this.orm.call(RESULT_MODEL, "sample_drive", [this.sampleId]);
    if (this.state.folderId && !this.state.drive.folders.some((folder) => folder.id === this.state.folderId)) {
      this.state.folderId = null;
      this.state.directory = [];
    }
  }

  get sampleId() {
    return this.props.record.data.sample_id.id;
  }

  get isDraft() {
    return this.props.record.data.status === "none";
  }

  get linkedVersionIds() {
    return this.props.record.data.file_version_ids.currentIds;
  }

  get folders() {
    return this.state.drive.folders;
  }

  get currentFolder() {
    return this.folders.find((folder) => folder.id === this.state.folderId);
  }

  get canChangeFolders() {
    const data = this.props.record.data;
    return data.can_create_sample_folders || data.can_join_sample_folders;
  }

  // Where uploads go: the open folder when it takes files, or the only one that does.
  get uploadFolder() {
    const open = this.currentFolder;
    if (open) {
      return open.can_write ? open : null;
    }
    const writable = this.folders.filter((folder) => folder.can_write);
    return writable.length === 1 ? writable[0] : null;
  }

  get breadcrumbs() {
    const crumbs = [{ name: _t("Files"), folderId: null, depth: 0 }];
    if (this.currentFolder) {
      crumbs.push({ name: this.currentFolder.name, folderId: this.currentFolder.id, depth: 0 });
      this.state.directory.forEach((name, index) => {
        crumbs.push({ name, folderId: this.currentFolder.id, depth: index + 1 });
      });
    }
    return crumbs;
  }

  fileName(file) {
    return file.path.split("/").pop();
  }

  kindOf(file) {
    const extension = this.fileName(file).split(".").pop().toLowerCase();
    return Object.keys(KINDS).find((kind) => KINDS[kind].includes(extension)) || "other";
  }

  iconOf(file) {
    return ICONS[this.kindOf(file)];
  }

  isLinked(file) {
    return this.linkedVersionIds.includes(file.version_id);
  }

  savedOn(file) {
    return formatDateTime(deserializeDateTime(file.saved));
  }

  // What the open place holds: the folders at the top; inside a folder its subfolders and files. A search lists
  // the matching files of the place and everything under it.
  get items() {
    const query = this.state.query.trim().toLowerCase();
    const folder = this.currentFolder;
    if (!folder && !query) {
      return {
        folders: this.folders.map((row) => ({
          key: `folder-${row.id}`,
          name: row.name,
          count: this.state.drive.files.filter((file) => file.folder_id === row.id).length,
          open: () => this.openFolder(row.id),
        })),
        files: [],
      };
    }
    const prefix = this.state.directory.length ? `${this.state.directory.join("/")}/` : "";
    const inside = this.state.drive.files.filter(
      (file) => (!folder || file.folder_id === folder.id) && file.path.startsWith(prefix)
    );
    if (query) {
      return { folders: [], files: inside.filter((file) => this.fileName(file).toLowerCase().includes(query)) };
    }
    const names = new Map();
    const files = [];
    for (const file of inside) {
      const rest = file.path.slice(prefix.length).split("/");
      if (rest.length === 1) {
        files.push(file);
      } else {
        names.set(rest[0], (names.get(rest[0]) || 0) + 1);
      }
    }
    return {
      folders: [...names].map(([name, count]) => ({
        key: `directory-${name}`,
        name,
        count,
        open: () => this.state.directory.push(name),
      })),
      files,
    };
  }

  get isEmpty() {
    const { folders, files } = this.items;
    return !folders.length && !files.length;
  }

  openFolder(folderId) {
    this.state.folderId = folderId;
    this.state.directory = [];
    this.state.query = "";
  }

  goTo(crumb) {
    this.state.folderId = crumb.folderId;
    this.state.directory = this.state.directory.slice(0, crumb.depth);
    this.state.query = "";
  }

  get canMakeFolder() {
    return Boolean(this.currentFolder?.can_write);
  }

  // A subfolder exists once a file is uploaded into it, so a new one is only opened, empty, to upload into.
  onFolderName(event) {
    if (event.key === "Escape") {
      this.state.naming = false;
    } else if (event.key === "Enter") {
      const name = event.target.value.trim();
      if (!name || name.includes("/") || name === "." || name === "..") {
        this.notification.add(_t("A folder name has no slash and is not empty."), { type: "warning" });
        return;
      }
      this.state.naming = false;
      this.state.directory.push(name);
    }
  }

  onQuery(event) {
    this.state.query = event.target.value;
  }

  async address(file) {
    return this.orm.call(RESULT_MODEL, "file_address", [file.id]);
  }

  async download(file) {
    const link = document.createElement("a");
    link.href = await this.address(file);
    link.target = "_blank";
    link.rel = "noopener";
    link.click();
  }

  // A file the viewer shows opens there, read-only, in a new tab; an image is previewed here; anything else downloads.
  async show(file) {
    if (file.view_url) {
      browser.open(file.view_url, "_blank", "noopener");
    } else if (this.kindOf(file) === "image") {
      this.state.preview = { file, url: await this.address(file) };
    } else {
      await this.download(file);
    }
  }

  closePreview() {
    this.state.preview = null;
  }

  onPreviewKey(event) {
    if (event.key === "Escape") {
      this.closePreview();
    }
  }

  async edit(file) {
    this.action.doAction(await this.orm.call(FILE_MODEL, "action_open_editor", [[file.id]]));
  }

  async toggleLink(file) {
    const record = this.props.record;
    if (!(await record.save())) {
      return;
    }
    if (this.isLinked(file)) {
      await this.orm.write(RESULT_MODEL, [record.resId], { file_version_ids: [[3, file.version_id]] });
    } else {
      await this.orm.call(FILE_MODEL, "action_link_to_result", [[file.id]], {
        context: { test_result_id: record.resId },
      });
    }
    await record.load();
  }

  onCreateFolders() {
    return this.changeFolders("create_sample_folders");
  }

  onJoinFolders() {
    return this.changeFolders("join_sample_folders");
  }

  async changeFolders(method) {
    this.state.busy = true;
    try {
      await this.orm.call(RESULT_MODEL, method, [this.sampleId]);
      await this.load();
    } finally {
      this.state.busy = false;
    }
  }

  onChosen(event) {
    const files = [...event.target.files];
    event.target.value = "";
    return this.uploadAll(files);
  }

  onDragOver(event) {
    if (this.uploadFolder && event.dataTransfer.types.includes("Files")) {
      event.preventDefault();
      this.state.dragging = true;
    }
  }

  onDragLeave(event) {
    if (!event.currentTarget.contains(event.relatedTarget)) {
      this.state.dragging = false;
    }
  }

  onDrop(event) {
    event.preventDefault();
    this.state.dragging = false;
    return this.uploadAll([...event.dataTransfer.files].filter((file) => file.type || file.size));
  }

  async uploadAll(files) {
    const folder = this.uploadFolder;
    if (!files.length) {
      return;
    }
    if (!folder) {
      this.notification.add(_t("Open a folder that takes files to upload."), { type: "warning" });
      return;
    }
    const record = this.props.record;
    if (!(await record.save())) {
      return;
    }
    const prefix = this.state.directory.length ? `${this.state.directory.join("/")}/` : "";
    const uploadedPaths = [];
    this.state.busy = true;
    try {
      for (const file of files) {
        const path = prefix + file.name;
        const upload = await this.upload(record.resId, folder.id, path, file);
        if (upload && ["completed", "unchanged", "conflict"].includes(upload.status)) {
          uploadedPaths.push(path);
        }
      }
    } finally {
      this.state.busy = false;
      this.state.progress = "";
      await this.load();
      // Auto-link files uploaded directly inside a result form so users don't have to click the link icon separately.
      if (uploadedPaths.length) {
        const toLink = (this.state.files || []).filter(
          (item) => uploadedPaths.includes(item.path) && !this.isLinked(item),
        );
        if (toLink.length) {
          await this.orm.call(
            FILE_MODEL,
            "action_link_to_result",
            [toLink.map((item) => item.id)],
            { context: { test_result_id: record.resId } },
          );
        }
      }
      await record.load();
    }
  }

  async upload(resultId, folderId, path, file) {
    const call = (method, ...args) => this.orm.call(RESULT_MODEL, method, [[resultId], ...args]);
    const sha256 = await this.hash(file);
    let upload = await call("prepare_file_upload", folderId, path, file.size, sha256);
    if (upload.status === "prepared") {
      await this.putParts(call, upload, file);
      upload = await call("finalize_file_upload", upload.id);
    }
    for (let tries = 0; WAITING.includes(upload.status) && tries < POLL_TRIES; tries++) {
      this.state.progress = _t("Storing %s", file.name);
      await new Promise((resolve) => setTimeout(resolve, POLL_MILLISECONDS));
      upload = await call("file_upload_status", upload.id);
    }
    this.report(file, upload);
    return upload;
  }

  async hash(file) {
    const digest = new Sha256();
    const reader = file.stream().getReader();
    let read = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) {
        return digest.hex();
      }
      digest.update(value);
      read += value.length;
      this.state.progress = _t("Reading %(file)s: %(percent)s%", {
        file: file.name,
        percent: Math.floor((read * 100) / file.size),
      });
    }
  }

  async putParts(call, upload, file) {
    for (let first = 1; first <= upload.part_count; first += PARTS_PER_REQUEST) {
      const numbers = [];
      for (let number = first; number < first + PARTS_PER_REQUEST && number <= upload.part_count; number++) {
        numbers.push(number);
      }
      for (const part of await call("file_upload_parts", upload.id, numbers)) {
        this.state.progress = _t("Uploading %(file)s: %(percent)s%", {
          file: file.name,
          percent: Math.floor(((part.number - 1) * 100) / upload.part_count),
        });
        const start = (part.number - 1) * upload.part_size;
        const response = await fetch(part.url, { method: "PUT", body: file.slice(start, start + upload.part_size) });
        if (!response.ok) {
          throw new Error(_t("The bucket refused part %(part)s of %(file)s.", { part: part.number, file: file.name }));
        }
      }
    }
  }

  report(file, upload) {
    if (upload.status === "completed" || upload.status === "unchanged") {
      this.notification.add(_t("%s uploaded.", file.name), { type: "success" });
    } else if (upload.status === "conflict") {
      this.notification.add(_t("%s was saved meanwhile; yours is kept as a conflict version.", file.name), {
        type: "warning",
      });
    } else if (WAITING.includes(upload.status)) {
      this.notification.add(_t("%s is still being stored.", file.name), { type: "info" });
    } else {
      this.notification.add(_t("%(file)s was not uploaded: %(code)s", { file: file.name, code: upload.failure_code }), {
        type: "danger",
      });
    }
  }
}

registry.category("view_widgets").add("result_file_upload", {
  component: ResultFileUpload,
  fieldDependencies: [
    { name: "sample_id", type: "many2one", relation: "medilab.sample" },
    { name: "status", type: "selection" },
    { name: "file_version_ids", type: "many2many", relation: "medilab.laboratory.file.version" },
    { name: "can_create_sample_folders", type: "boolean" },
    { name: "can_join_sample_folders", type: "boolean" },
  ],
});
