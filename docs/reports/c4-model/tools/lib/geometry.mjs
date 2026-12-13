// Measures a layout: crossings, lines through boxes, labels on top of other things, size and length.

export const EPS = 0.5;

export function segments(points) {
  const out = [];
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    if (Math.abs(a.x - b.x) < EPS && Math.abs(a.y - b.y) < EPS) continue;
    out.push({ a, b, vertical: Math.abs(a.x - b.x) < EPS });
  }
  return out;
}

function inside(v, lo, hi) {
  return v > lo + EPS && v < hi - EPS;
}

// A horizontal and a vertical segment cross when each passes strictly through the other.
export function cross(s, t) {
  if (s.vertical === t.vertical) return false;
  const v = s.vertical ? s : t;
  const h = s.vertical ? t : s;
  const x = v.a.x;
  const y = h.a.y;
  return inside(x, Math.min(h.a.x, h.b.x), Math.max(h.a.x, h.b.x)) && inside(y, Math.min(v.a.y, v.b.y), Math.max(v.a.y, v.b.y));
}

// Two collinear segments that share more than a point run on top of each other.
export function overlap(s, t) {
  if (s.vertical !== t.vertical) return false;
  if (s.vertical) {
    if (Math.abs(s.a.x - t.a.x) > EPS) return false;
    const lo = Math.max(Math.min(s.a.y, s.b.y), Math.min(t.a.y, t.b.y));
    const hi = Math.min(Math.max(s.a.y, s.b.y), Math.max(t.a.y, t.b.y));
    return hi - lo > EPS;
  }
  if (Math.abs(s.a.y - t.a.y) > EPS) return false;
  const lo = Math.max(Math.min(s.a.x, s.b.x), Math.min(t.a.x, t.b.x));
  const hi = Math.min(Math.max(s.a.x, s.b.x), Math.max(t.a.x, t.b.x));
  return hi - lo > EPS;
}

export function segmentHitsRect(s, r) {
  const x1 = Math.min(s.a.x, s.b.x);
  const x2 = Math.max(s.a.x, s.b.x);
  const y1 = Math.min(s.a.y, s.b.y);
  const y2 = Math.max(s.a.y, s.b.y);
  return x2 > r.x + EPS && x1 < r.x + r.w - EPS && y2 > r.y + EPS && y1 < r.y + r.h - EPS;
}

export function rectsOverlap(a, b) {
  return a.x < b.x + b.w - EPS && b.x < a.x + a.w - EPS && a.y < b.y + b.h - EPS && b.y < a.y + a.h - EPS;
}

function length(points) {
  return segments(points).reduce((n, s) => n + Math.abs(s.a.x - s.b.x) + Math.abs(s.a.y - s.b.y), 0);
}

// An edge may touch a person only where the person has a body: the head is narrower than the box.
export function personEndOk(p, r) {
  const onTop = Math.abs(p.y - r.y) < EPS;
  if (onTop) return Math.abs(p.x - (r.x + r.w / 2)) < EPS;
  const onSide = Math.abs(p.x - r.x) < EPS || Math.abs(p.x - (r.x + r.w)) < EPS;
  if (onSide) return p.y >= r.y + (0.4 + 0.175) * r.w;
  return true;
}

export function measure(layout, model, view) {
  const ids = Object.keys(layout.edges);
  const segs = Object.fromEntries(ids.map((id) => [id, segments(layout.edges[id].points)]));
  const report = { crossings: 0, overlaps: 0, throughBox: 0, labelHits: 0, personEnds: 0, details: [] };

  for (let i = 0; i < ids.length; i++) {
    for (let j = i + 1; j < ids.length; j++) {
      for (const s of segs[ids[i]]) {
        for (const t of segs[ids[j]]) {
          if (cross(s, t)) report.crossings++;
          if (overlap(s, t)) {
            report.overlaps++;
            report.details.push(`overlap ${ids[i]} ${ids[j]}`);
          }
        }
      }
    }
  }

  const nodeEntries = Object.entries(layout.nodes);
  for (const id of ids) {
    const rel = model.relationships.get(id);
    for (const [nid, r] of nodeEntries) {
      const own = nid === rel.sourceId || nid === rel.destinationId;
      const hits = segs[id].filter((s) => segmentHitsRect(s, r));
      if (hits.length && !own) {
        report.throughBox++;
        report.details.push(`edge ${id} through ${nid}`);
      }
      if (own && hits.length) {
        report.throughBox++;
        report.details.push(`edge ${id} runs inside its own end ${nid}`);
      }
    }
    const pts = layout.edges[id].points;
    for (const [nid, p] of [[rel.sourceId, pts[0]], [rel.destinationId, pts[pts.length - 1]]]) {
      if (model.elements.get(nid).style.shape === 'Person' && !personEndOk(p, layout.nodes[nid])) {
        report.personEnds++;
        report.details.push(`edge ${id} meets person ${nid} beside the head`);
      }
    }
  }

  // A boundary may hold only its own members: an element of another level inside it would read as a member.
  report.intrusions = 0;
  for (const [bid, rect] of Object.entries(layout.boundaries)) {
    const own = new Set(layout.members[bid]);
    const near = { x: rect.x - 30, y: rect.y - 30, w: rect.w + 60, h: rect.h + 60 };
    for (const [nid, r] of nodeEntries) {
      if (!own.has(nid) && rectsOverlap(near, r)) {
        report.intrusions++;
        report.details.push(`${nid} inside boundary ${bid}`);
      }
    }
  }

  // An edge crosses a boundary's border once if one end is inside, never otherwise, and never runs along or over its name.
  report.borderFaults = 0;
  for (const [bid, rect] of Object.entries(layout.boundaries)) {
    const own = new Set(layout.members[bid]);
    const t = model.profile.text;
    const name = { x: rect.x, y: rect.y + rect.h - 80 * t, w: 360 * t, h: 80 * t };
    const borders = [
      { a: { x: rect.x, y: rect.y }, b: { x: rect.x + rect.w, y: rect.y }, vertical: false },
      { a: { x: rect.x, y: rect.y + rect.h }, b: { x: rect.x + rect.w, y: rect.y + rect.h }, vertical: false },
      { a: { x: rect.x, y: rect.y }, b: { x: rect.x, y: rect.y + rect.h }, vertical: true },
      { a: { x: rect.x + rect.w, y: rect.y }, b: { x: rect.x + rect.w, y: rect.y + rect.h }, vertical: true },
    ];
    for (const id of ids) {
      const rel = model.relationships.get(id);
      const expected = own.has(rel.sourceId) !== own.has(rel.destinationId) ? 1 : 0;
      let crossings = 0;
      for (const s of segs[id]) {
        for (const border of borders) {
          if (cross(s, border)) crossings++;
          const gap = s.vertical === border.vertical ? (s.vertical ? Math.abs(s.a.x - border.a.x) : Math.abs(s.a.y - border.a.y)) : Infinity;
          if (gap < 20) {
            const lo = s.vertical ? [s.a.y, s.b.y] : [s.a.x, s.b.x];
            const blo = border.vertical ? [border.a.y, border.b.y] : [border.a.x, border.b.x];
            if (Math.min(Math.max(...lo), Math.max(...blo)) - Math.max(Math.min(...lo), Math.min(...blo)) > EPS) {
              report.borderFaults++;
              report.details.push(`edge ${id} runs along boundary ${bid}`);
            }
          }
        }
        if (segmentHitsRect(s, name)) {
          report.borderFaults++;
          report.details.push(`edge ${id} over the name of boundary ${bid}`);
        }
      }
      if (crossings !== expected) {
        report.borderFaults++;
        report.details.push(`edge ${id} crosses boundary ${bid} ${crossings} times`);
      }
      const l = layout.edges[id].label;
      if (l && rectsOverlap(l, name)) {
        report.borderFaults++;
        report.details.push(`label ${id} over the name of boundary ${bid}`);
      }
      if (l && borders.some((border) => segmentHitsRect(border, l))) {
        report.borderFaults++;
        report.details.push(`label ${id} on the border of boundary ${bid}`);
      }
    }
  }

  // A profile that straightens lines keeps room around each label, so it is plain which line it names.
  const room = model.profile.straighten ? 12 : 0;
  const labels = ids.filter((id) => layout.edges[id].label).map((id) => [id, layout.edges[id].label]);
  for (let i = 0; i < labels.length; i++) {
    const [id, l] = labels[i];
    for (const [nid, r] of nodeEntries) {
      if (rectsOverlap(l, r)) {
        report.labelHits++;
        report.details.push(`label ${id} on ${nid}`);
      }
    }
    for (let j = i + 1; j < labels.length; j++) {
      if (rectsOverlap(l, labels[j][1])) {
        report.labelHits++;
        report.details.push(`label ${id} on label ${labels[j][0]}`);
      }
    }
    for (const other of ids) {
      if (other === id) continue;
      const around = { x: l.x - room, y: l.y - room, w: l.w + 2 * room, h: l.h + 2 * room };
      if (segs[other].some((s) => segmentHitsRect(s, around))) {
        report.labelHits++;
        report.details.push(`label ${id} on edge ${other}`);
      }
    }
  }

  const all = [...Object.values(layout.nodes), ...Object.values(layout.boundaries)];
  const xs = all.flatMap((r) => [r.x, r.x + r.w]).concat(ids.flatMap((id) => layout.edges[id].points.map((p) => p.x)));
  const ys = all.flatMap((r) => [r.y, r.y + r.h]).concat(ids.flatMap((id) => layout.edges[id].points.map((p) => p.y)));
  report.width = Math.max(...xs) - Math.min(...xs);
  report.height = Math.max(...ys) - Math.min(...ys);
  report.area = report.width * report.height;
  report.length = ids.reduce((n, id) => n + length(layout.edges[id].points), 0);
  report.bends = ids.reduce((n, id) => n + Math.max(0, segs[id].length - 1), 0);
  report.hard = report.overlaps + report.throughBox + report.labelHits + report.personEnds + report.intrusions + report.borderFaults;
  report.view = view.key;
  report.bendsFirst = Boolean(model.profile.straighten);
  return report;
}

// Lower is better, compared in the agreed order: hard faults, crossings, size, then length and bends.
// A profile that straightens lines counts bends right after crossings, before size.
export function better(a, b) {
  if (a.hard !== b.hard) return a.hard < b.hard;
  if (a.crossings !== b.crossings) return a.crossings < b.crossings;
  if (a.bendsFirst && a.bends !== b.bends) return a.bends < b.bends;
  const areaGap = (a.area - b.area) / Math.max(a.area, b.area);
  if (Math.abs(areaGap) > 0.02) return areaGap < 0;
  return a.length + 300 * a.bends < b.length + 300 * b.bends;
}
