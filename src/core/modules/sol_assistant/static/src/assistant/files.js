import { humanSize } from "@web/core/utils/binary";
import { DEFAULT_MAX_FILE_SIZE } from "@web/core/utils/files";
import { session } from "@web/session";

// The files a message takes: images, which the assistant reads, and documents, which it only keeps for attaching to a
// record. Each document type with the icon it shows.
export const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
const DOCUMENTS = {
  pdf: "picture_as_pdf",
  doc: "description",
  docx: "description",
  odt: "description",
  xls: "table_chart",
  xlsx: "table_chart",
  ods: "table_chart",
  csv: "table_chart",
  ppt: "slideshow",
  pptx: "slideshow",
  odp: "slideshow",
};
// What the file picker offers.
export const ACCEPTED = [...IMAGE_TYPES, ...Object.keys(DOCUMENTS).map((extension) => `.${extension}`)].join(",");

function extension(name) {
  return (name || "").split(".").at(-1).toLowerCase();
}

export function isImage(file) {
  return IMAGE_TYPES.includes(file.mimetype ?? file.type);
}

export function isDocument(file) {
  return extension(file.name) in DOCUMENTS;
}

export function fileIcon(file) {
  return DOCUMENTS[extension(file.name)] || "draft";
}

export function fileSize(file) {
  return file.size ? `${humanSize(file.size)}` : "";
}

// The largest file the server takes.
export function uploadLimit() {
  return session.max_file_upload_size || DEFAULT_MAX_FILE_SIZE;
}
