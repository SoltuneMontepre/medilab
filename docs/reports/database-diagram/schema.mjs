// Reads the Prisma files of the documentation into tables with their columns, keys and foreign keys.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../infrastructure/database");
const FILES = ["laboratory/laboratory.prisma", "ecommerce/ecommerce.prisma", "onboarding/onboarding.prisma", "inventory/inventory.prisma"];

const TYPE = { Int: "int", BigInt: "bigint", String: "varchar", Boolean: "bool", DateTime: "timestamp", Decimal: "decimal", Float: "float", Json: "jsonb", Bytes: "bytea" };

function sqlType(type, attrs) {
  const db = attrs.match(/@db\.(\w+)/);
  if (db) {
    const t = db[1].toLowerCase();
    if (t === "text") return "text";
    if (t === "date") return "date";
    if (t.startsWith("timestamp")) return "timestamp";
    if (t === "varchar") return "varchar";
    if (t === "doubleprecision") return "float";
    return t;
  }
  return TYPE[type] || type;
}

export function readSchema() {
  const tables = new Map();
  for (const file of FILES) {
    const models = new Map();
    const text = readFileSync(`${ROOT}/${file}`, "utf8");
    for (const m of text.matchAll(/^model (\w+) \{([\s\S]*?)^\}/gm)) {
      models.set(m[1], { name: m[1], body: m[2], file });
    }
    readFile(models, tables);
  }
  return tables;
}

function readFile(models, tables) {
  for (const model of models.values()) {
    const lines = model.body.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("//"));
    const map = model.body.match(/@@map\("([^"]+)"\)/);
    const name = map ? map[1] : model.name;
    const columns = [];
    const fks = [];
    const compositeId = model.body.match(/@@id\(\[([^\]]+)\]/);
    const idCols = compositeId ? compositeId[1].split(",").map((s) => s.trim()) : [];
    const uniques = [...model.body.matchAll(/@@unique\(\[([^\]]+)\]/g)].map((u) => u[1].split(",").map((s) => s.trim()));
    for (const line of lines) {
      if (line.startsWith("@@")) continue;
      const f = line.match(/^(\w+)\s+(\w+)(\[\])?(\?)?\s*(.*)$/);
      if (!f) continue;
      const [, field, type, list, optional, attrs] = f;
      if (models.has(type)) {
        const rel = attrs.match(/@relation\((?:[^)]*?)fields:\s*\[([^\]]+)\],\s*references:\s*\[([^\]]+)\]/);
        if (rel && !list) {
          const target = models.get(type);
          const tmap = target.body.match(/@@map\("([^"]+)"\)/);
          fks.push({ column: rel[1].trim(), target: tmap ? tmap[1] : target.name, targetColumn: rel[2].trim() });
        }
        continue;
      }
      if (list) continue;
      columns.push({
        name: field,
        type: sqlType(type, attrs),
        nullable: Boolean(optional),
        pk: /@id\b/.test(attrs) || idCols.includes(field),
        unique: /@unique\b/.test(attrs),
      });
    }
    for (const fk of fks) {
      const col = columns.find((c) => c.name === fk.column);
      if (col) { col.fk = fk.target; fk.nullable = col.nullable; fk.unique = col.unique || col.pk && idCols.length <= 1; }
    }
    for (const group of uniques) {
      if (group.length === 1) { const c = columns.find((x) => x.name === group[0]); if (c) c.unique = true; }
      else for (const g of group) { const c = columns.find((x) => x.name === g); if (c && !c.pk && !c.fk) c.uniqueGroup = true; }
    }
    const existing = tables.get(name);
    if (existing) {
      for (const c of columns) if (!existing.columns.some((e) => e.name === c.name)) existing.columns.push(c);
      for (const fk of fks) if (!existing.fks.some((e) => e.column === fk.column)) existing.fks.push(fk);
    } else {
      tables.set(name, { name, columns, fks, file: model.file });
    }
  }
}

if ((process.argv[1] || "").endsWith("schema.mjs")) {
  const tables = readSchema();
  for (const t of [...tables.values()].sort((a, b) => a.name.localeCompare(b.name))) {
    const keys = t.columns.filter((c) => c.pk || c.fk || c.unique).length;
    console.log(`${t.name}\t${t.columns.length}\t${keys}\t${t.fks.length}\t${t.file.split("/")[0]}`);
  }
}
