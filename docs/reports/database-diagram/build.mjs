// Draws the physical ERDs of the report's Section IV.2 in crow's foot notation from the Prisma files.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { readSchema } from "./schema.mjs";

const ODOO = new Set(`res_partner res_users res_groups hr_department hr_employee ir_attachment mail_message
  mail_message_subtype mail_notification calendar_event discuss_channel sale_order sale_order_line account_tax
  account_tax_sale_order_line_rel account_move account_move_line account_payment payment_transaction product_template
  product_combo product_combo_item product_combo_product_template_rel product_supplierinfo product_taxes_rel
  rating_rating`.split(/\s+/));
const m = (s) => s.split(/\s+/).filter(Boolean).map((n) => (ODOO.has(n) ? n : `medilab_${n}`));

const FIGURES = [
  { id: "4.2.1a", title: "Test catalog, parameters, sample types, units and methods", tables: m(`
    test_parameter parameter_group test_parameter_group_rel sample_type test_parameter_sample_type_rel measurement_unit
    unit_category parameter_method parameter_method_sample_type testing_field testing_method testing_method_step
    sampling_requirement`) },
  { id: "4.2.1b", title: "Regulations, accreditation, equipment and locations", tables: m(`
    regulation regulation_limit regulation_sample_type_rel quality_registration quality_registration_parameter_method_rel
    accreditation_certificate accreditation_scope_line accreditation_scope_line_parameter_rel
    accreditation_scope_line_sample_type_rel machine machine_service machine_method chemical chemical_method_rel location
    location_unavailability`) },
  { id: "4.2.1c", title: "Test requests, samples and chain of custody", tables: m(`
    customer res_partner test_request request_party committed_date_change sample expected_sampling
    expected_sampling_medilab_testing_method_rel sample_test sample_handover sample_photo_rel ir_attachment
    handover_record handover_record_sample sample_return`) },
  { id: "4.2.1d", title: "Testing tasks, machine scheduling and outsourcing", tables: m(`
    task_type task task_reassign task_medilab_task_reassign_rel task_moved_out_by_rel calendar_event machine_booking
    plan_revision plan_revision_move overtime parameter_authorization subcontractor subcontract_dispatch
    subcontract_dispatch_test_rel`) },
  { id: "4.2.1e", title: "Results, test reports, change requests and signing", tables: m(`
    test_result test_report report_template report_template_version test_report_draft test_report_draft_result_rel
    test_report_candidate test_report_candidate_result_rel change_request signing_process signing_process_level_rel
    signature signing_certificate digital_signature approval_chain approval_level`) },
  { id: "4.2.2a", title: "Users, roles and permissions, audit trail and document locks", tables: m(`
    res_users res_groups hr_department hr_employee person user_link role person_role_rel role_grant permission
    role_permission_rel person_permission_rel audit_entry audit_change document_lock document_lock_watcher_rel`) },
  { id: "4.2.2b", title: "Notifications, push delivery and scheduled jobs", tables: m(`
    mail_message_subtype notification_event_recipient notification_preference mail_message discuss_channel
    mail_notification mobile_device push_delivery scheduled_job job_item job_run archive_file`) },
  { id: "4.2.2c", title: "Laboratory file synchronization", tables: m(`
    laboratory_folder laboratory_folder_member laboratory_sync_rule laboratory_file laboratory_file_version
    laboratory_content laboratory_upload laboratory_device laboratory_sign_in_attempt laboratory_file_change
    laboratory_editing_session laboratory_file_lock`) },
  { id: "4.2.3a", title: "Orders, quotations, invoicing and payments", tables: m(`
    sale_order order_sample sale_order_line account_tax_sale_order_line_rel quotation quotation_sampling
    quotation_sampling_medilab_testing_method_rel order_template order_template_line cancellation_request
    payment_request account_move account_move_line account_payment payment_transaction reconciliation_day`) },
  { id: "4.2.3b", title: "Catalog, pricing, taxes and customer support", tables: m(`
    customer_sales_terms product_template parameter_price price_period account_tax tax tax_rate product_taxes_rel
    product_combo_product_template_rel product_combo product_combo_item product_supplierinfo support_request
    rating_rating notification_contact`) },
  { id: "4.2.4", title: "Onboarding crawler and staged records", tables: m(`
    onboarding_source onboarding_organisation onboarding_sector onboarding_run onboarding_run_sector_rel
    onboarding_snapshot onboarding_staged_record`) },
];

const HERE = dirname(fileURLToPath(import.meta.url));
const FONT = 11;
// Printable area of the report page in points, less room for the caption.
const PAGE_W = 487;
const PAGE_H = 640;
const ROW = 17;
const HEAD = 22;
const PAD = 6;
const CHAR = FONT * 0.55;
const KEYW = 34;

function checkCoverage(tables) {
  const seen = new Map();
  for (const f of FIGURES) for (const t of f.tables) {
    if (!tables.has(t)) throw new Error(`${f.id}: no table ${t}`);
    if (seen.has(t)) throw new Error(`${t} in ${seen.get(t)} and ${f.id}`);
    seen.set(t, f.id);
  }
  const missing = [...tables.values()].filter((t) => !t.file.startsWith("inventory") && !seen.has(t.name)).map((t) => t.name);
  if (missing.length) throw new Error(`Tables in no figure: ${missing.join(", ")}`);
}

/** The rows an entity shows: its primary key, foreign key and unique columns, the primary key first. */
function rowsOf(table, inFigure) {
  const rows = table.columns.filter((c) => c.pk || c.fk || c.unique);
  rows.sort((a, b) => (b.pk ? 2 : 0) - (a.pk ? 2 : 0) || (b.fk ? 1 : 0) - (a.fk ? 1 : 0));
  return rows.map((c) => ({
    name: c.name,
    type: c.type,
    key: [c.pk && "PK", c.fk && "FK", !c.pk && c.unique && "UK"].filter(Boolean).join(","),
    nullable: c.nullable,
    outside: c.fk && !inFigure.has(c.fk) ? c.fk : null,
  }));
}

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");

async function layoutFigure(figure, tables, perRow, placement) {
  const inFigure = new Set(figure.tables);
  const nodes = [];
  const edges = [];
  const entities = new Map();
  for (const name of figure.tables) {
    const table = tables.get(name);
    const rows = rowsOf(table, inFigure);
    const rowW = Math.max(...rows.map((r) => r.name.length + (r.outside ? r.outside.length + 3 : 0)), 4) * CHAR;
    const width = Math.ceil(Math.max(KEYW + rowW + PAD * 2 + 10, name.length * FONT * 0.6 + PAD * 2 + 6));
    const height = HEAD + rows.length * ROW + 4;
    nodes.push({ id: name, width, height });
    entities.set(name, { table, rows, width, height });
  }
  const pairs = new Map();
  for (const name of figure.tables) for (const fk of tables.get(name).fks) {
    if (!inFigure.has(fk.target)) continue;
    const key = `${fk.target}>${name}`;
    pairs.set(key, (pairs.get(key) || 0) + 1);
  }
  for (const name of figure.tables) {
    for (const fk of tables.get(name).fks) {
      if (!inFigure.has(fk.target)) continue;
      const named = fk.target === name || pairs.get(`${fk.target}>${name}`) > 1;
      const label = named ? fk.column : null;
      edges.push({
        id: `${name}.${fk.column}`, sources: [fk.target], targets: [name], fk,
        labels: label ? [{ text: label, width: label.length * 5.5 + 4, height: 12 }] : [],
      });
    }
  }
  const graph = await ELK.layout({
    id: "root",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "DOWN",
      "elk.edgeRouting": "ORTHOGONAL",
      "elk.layered.layering.strategy": "COFFMAN_GRAHAM",
      "elk.layered.layering.coffmanGraham.layerBound": String(perRow),
      "elk.layered.spacing.nodeNodeBetweenLayers": "44",
      "elk.spacing.nodeNode": "20",
      "elk.layered.spacing.edgeNodeBetweenLayers": "12",
      "elk.layered.spacing.edgeEdgeBetweenLayers": "7",
      "elk.spacing.edgeEdge": "9",
      "elk.spacing.edgeNode": "12",
      "elk.spacing.edgeLabel": "2",
      "elk.edgeLabels.placement": "HEAD",
      "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
      "elk.layered.crossingMinimization.thoroughness": "100",
      "elk.layered.nodePlacement.strategy": placement,
      "elk.layered.compaction.postCompaction.strategy": "EDGE_LENGTH",
      "elk.layered.nodePlacement.bk.fixedAlignment": "BALANCED",
      "elk.layered.mergeEdges": "false",
      "elk.separateConnectedComponents": "true",
      "elk.aspectRatio": "0.8",
      "elk.spacing.componentComponent": "26",
      "elk.padding": "[top=10,left=10,bottom=10,right=10]",
    },
    children: nodes,
    edges: edges.map(({ id, sources, targets, labels }) => ({ id, sources, targets, labels })),
  });
  return { graph, entities, edges };
}

/** One end of a relationship at point (x, y), the line leaving the table along (dx, dy): two marks, the outer one at the table. */
function endMarks(x, y, dx, dy, kind) {
  const px = -dy, py = dx;
  const P = (along, across) => `${x + dx * along + px * across},${y + dy * along + py * across}`;
  const bar = (along) => `<path d="M${P(along, -6)} L${P(along, 6)}" class="m"/>`;
  const ring = (along) => `<circle cx="${x + dx * along}" cy="${y + dy * along}" r="3.6" class="o"/>`;
  if (kind === "zero-many" || kind === "many") {
    return `<path d="M${P(0, -6)} L${P(11, 0)} L${P(0, 6)}" class="m"/>` + (kind === "zero-many" ? ring(15) : bar(15));
  }
  return bar(5) + (kind === "zero-one" ? ring(13) : bar(10));
}

function unit(a, b) {
  const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
  return [dx / len, dy / len];
}

function render(figure, { graph, entities, edges }) {
  const W = Math.max(Math.ceil(graph.width), 430);
  const legendH = 44;
  const H = Math.ceil(graph.height) + legendH;
  const parts = [];
  parts.push(`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" font-family="Consolas, 'Cascadia Mono', monospace" font-size="${FONT}">`);
  parts.push(`<style>.m{fill:none;stroke:#111827;stroke-width:1.2}.o{fill:#fff;stroke:#111827;stroke-width:1.2}.l{fill:none;stroke:#111827;stroke-width:1}.h{font-family:'Segoe UI',Arial,sans-serif;font-weight:600}.g{font-family:'Segoe UI',Arial,sans-serif}.k{fill:#1e3a8a;font-weight:700;font-size:9.5px}.x{fill:#4b5563;font-style:italic}.lb{fill:#374151;font-size:9.5px}</style>`);
  parts.push(`<rect width="${W}" height="${H}" fill="#fff"/>`);
  const byId = new Map(edges.map((e) => [e.id, e]));
  for (const e of graph.edges || []) {
    const meta = byId.get(e.id);
    for (const s of e.sections || []) {
      const pts = [s.startPoint, ...(s.bendPoints || []), s.endPoint];
      const n = pts.length;
      parts.push(`<path d="M${pts.map((p) => `${p.x},${p.y}`).join(" L")}" class="l"/>`);
      const [pdx, pdy] = unit(pts[0], pts[1]);
      const [cdx, cdy] = unit(pts[n - 1], pts[n - 2]);
      parts.push(endMarks(pts[0].x, pts[0].y, pdx, pdy, meta.fk.nullable ? "zero-one" : "one"));
      parts.push(endMarks(pts[n - 1].x, pts[n - 1].y, cdx, cdy, meta.fk.unique ? "zero-one" : "zero-many"));
    }
    for (const l of e.labels || []) {
      parts.push(`<rect x="${l.x}" y="${l.y}" width="${l.width}" height="${l.height}" fill="#fff"/>`);
      parts.push(`<text x="${l.x + 2}" y="${l.y + 9.5}" class="lb">${esc(l.text)}</text>`);
    }
  }
  for (const node of graph.children) {
    const { rows, width, height } = entities.get(node.id);
    parts.push(`<g transform="translate(${node.x},${node.y})">`);
    parts.push(`<rect width="${width}" height="${height}" fill="#fff" stroke="#111827" stroke-width="1.2"/>`);
    parts.push(`<rect width="${width}" height="${HEAD}" fill="#dbe4f0" stroke="#111827" stroke-width="1.2"/>`);
    parts.push(`<text x="${width / 2}" y="${HEAD - 7}" text-anchor="middle" class="h" font-size="${FONT + 0.5}">${esc(node.id)}</text>`);
    const pkCount = rows.filter((r) => r.key.startsWith("PK")).length;
    rows.forEach((r, i) => {
      const ry = HEAD + i * ROW;
      if (i === pkCount && pkCount > 0 && pkCount < rows.length) parts.push(`<line x1="0" x2="${width}" y1="${ry}" y2="${ry}" stroke="#111827" stroke-width="0.8"/>`);
      parts.push(`<text x="${PAD}" y="${ry + 12.5}" class="k">${r.key}</text>`);
      const nm = r.key.startsWith("PK") ? `<tspan text-decoration="underline">${esc(r.name)}</tspan>` : esc(r.name);
      parts.push(`<text x="${PAD + KEYW}" y="${ry + 12.5}">${nm}</text>`);
      if (r.outside) parts.push(`<text x="${width - PAD}" y="${ry + 12.5}" text-anchor="end" class="x">→ ${esc(r.outside)}</text>`);
    });
    parts.push(`</g>`);
  }
  let ly = H - legendH + 12;
  let lx = 12;
  const put = (kind, label) => {
    parts.push(`<path d="M${lx},${ly} H${lx + 36}" class="l"/>${endMarks(lx + 36, ly, -1, 0, kind)}<text x="${lx + 42}" y="${ly + 4}" class="g" font-size="10">${label}</text>`);
    lx += 42 + label.length * 5.4 + 18;
  };
  put("one", "exactly one");
  put("zero-one", "zero or one");
  put("zero-many", "zero or many");
  ly += 18;
  parts.push(`<text x="12" y="${ly + 4}" class="g" font-size="10">PK primary key · FK foreign key · UK unique key · → table drawn in another figure</text>`);
  parts.push(`</svg>`);
  return { svg: parts.join(""), W, H };
}

/** The ELK layout library, which npm fetches into the temporary folder on the first run. */
function loadElk() {
  const folder = join(tmpdir(), "medilab-elkjs-0.12");
  if (!existsSync(join(folder, "node_modules", "elkjs"))) {
    execFileSync("npm", ["install", "--no-audit", "--no-fund", "--prefix", folder, "elkjs@0.12.2"], { stdio: "inherit", shell: true });
  }
  const Elk = createRequire(join(folder, "index.js"))("elkjs");
  return new Elk();
}

function browser() {
  const found = [process.env.BROWSER, "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find((p) => p && existsSync(p));
  if (!found) throw new Error("No Chromium browser found; set BROWSER to its path.");
  return found;
}

function writePng(svg, W, H, target, scale = 3) {
  const work = mkdtempSync(join(tmpdir(), "erd-"));
  try {
    const page = join(work, "page.html");
    writeFileSync(page, `<!doctype html><body style="margin:0;background:#fff">${svg}</body>`);
    execFileSync(browser(), ["--headless=new", "--disable-gpu", "--hide-scrollbars", `--force-device-scale-factor=${scale}`,
      `--window-size=${W},${H}`, `--screenshot=${target}`, pathToFileURL(page).href], { stdio: "ignore" });
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

const ELK = loadElk();
const tables = readSchema();
checkCoverage(tables);
const out = join(HERE, "final");
mkdirSync(out, { recursive: true });
const only = process.argv[2];
for (const figure of FIGURES) {
  if (only && figure.id !== only) continue;
  let best;
  for (const placement of ["BRANDES_KOEPF", "NETWORK_SIMPLEX", "LINEAR_SEGMENTS"]) for (let perRow = 2; perRow <= 10; perRow++) {
    const laid = await layoutFigure(figure, tables, perRow, placement);
    const drawn = render(figure, laid);
    const scale = Math.min(PAGE_W / drawn.W, PAGE_H / drawn.H);
    if (!best || scale > best.scale + 1e-6) best = { ...drawn, laid, scale };
  }
  const { svg, W, H, laid } = best;
  writePng(svg, W, H, join(out, `Figure ${figure.id} ${figure.title}.png`));
  console.log(`${figure.id}	${W}x${H}	${figure.tables.length} tables	${laid.edges.length} lines`);
}
