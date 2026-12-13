// Reads the workspace JSON that `structurizr export -f json` writes and resolves what each view shows.
import fs from 'node:fs';

const TYPE_NAMES = {
  person: 'Person',
  softwareSystem: 'Software System',
  container: 'Container',
  component: 'Component',
};

const DEFAULT_ELEMENT_STYLE = { background: '#dddddd', color: '#000000', shape: 'Box', fontSize: 24 };

function splitTags(tags) {
  return (tags || '').split(',').map((t) => t.trim()).filter(Boolean);
}

function collect(model) {
  const elements = new Map();
  const relationships = new Map();
  const add = (raw, type, parentId) => {
    elements.set(raw.id, {
      id: raw.id,
      type,
      name: raw.name,
      description: raw.description || '',
      technology: raw.technology || '',
      tags: splitTags(raw.tags),
      parentId,
    });
    for (const r of raw.relationships || []) {
      relationships.set(r.id, {
        id: r.id,
        sourceId: r.sourceId,
        destinationId: r.destinationId,
        description: r.description || '',
        technology: r.technology || '',
        tags: splitTags(r.tags),
      });
    }
  };
  for (const p of model.people || []) add(p, 'person', null);
  for (const s of model.softwareSystems || []) {
    add(s, 'softwareSystem', null);
    for (const c of s.containers || []) {
      add(c, 'container', s.id);
      for (const k of c.components || []) add(k, 'component', c.id);
    }
  }
  return { elements, relationships };
}

// Applies the element styles in the order of the element's tags, as Structurizr does.
function resolveStyle(element, styles) {
  const style = { ...DEFAULT_ELEMENT_STYLE };
  if (element.type === 'person') style.shape = 'Person';
  for (const tag of element.tags) {
    for (const s of styles.filter((x) => x.tag === tag)) {
      for (const [k, v] of Object.entries(s)) if (k !== 'tag') style[k] = v;
    }
  }
  return style;
}

function relationshipStyle(styles) {
  const style = { color: '#444444', fontSize: 24, thickness: 2 };
  for (const s of styles.filter((x) => x.tag === 'Relationship')) {
    for (const [k, v] of Object.entries(s)) if (k !== 'tag') style[k] = v;
  }
  return style;
}

export function loadWorkspace(path) {
  const ws = JSON.parse(fs.readFileSync(path, 'utf8'));
  const { elements, relationships } = collect(ws.model);
  const styles = ws.views.configuration?.styles || {};
  const elementStyles = styles.elements || [];
  for (const e of elements.values()) {
    e.style = resolveStyle(e, elementStyles);
    e.metadata = e.technology ? `[${TYPE_NAMES[e.type]}: ${e.technology}]` : `[${TYPE_NAMES[e.type]}]`;
  }
  const views = [];
  const kinds = [
    ['systemContextViews', 'systemContext'],
    ['containerViews', 'container'],
    ['componentViews', 'component'],
  ];
  for (const [field, kind] of kinds) {
    for (const v of ws.views[field] || []) {
      views.push({
        key: v.key,
        kind,
        order: v.order,
        title: v.name,
        description: v.description || '',
        scopeId: v.softwareSystemId || v.containerId,
        elementIds: v.elements.map((x) => x.id),
        relationshipIds: v.relationships.map((x) => x.id),
      });
    }
  }
  views.sort((a, b) => a.order - b.order);
  return { elements, relationships, views, relationshipStyle: relationshipStyle(styles.relationships || []) };
}

// The boundaries a view draws: the software system around its containers, and the container around its components.
export function boundariesOf(view, elements) {
  const shown = view.elementIds.map((id) => elements.get(id));
  if (view.kind === 'container') {
    return [{ id: view.scopeId, members: shown.filter((e) => e.parentId === view.scopeId).map((e) => e.id), children: [] }];
  }
  if (view.kind === 'component') {
    const container = elements.get(view.scopeId);
    const inner = { id: container.id, members: shown.filter((e) => e.parentId === container.id).map((e) => e.id), children: [] };
    const outer = {
      id: container.parentId,
      members: shown.filter((e) => e.parentId === container.parentId).map((e) => e.id),
      children: [inner],
    };
    return [outer];
  }
  return [];
}
