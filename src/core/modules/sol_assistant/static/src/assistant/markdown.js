import { markup } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function escape(text) {
  return text.replace(/[&<>"']/g, (character) => ENTITIES[character]);
}

// The Markdown the model writes, as safe HTML: the text is escaped first, then headings, lists, tables, code blocks,
// bold, italics and web links are turned into tags. Inline code is plain text, as it reads as technical; a record's code in it
// still becomes its chip. Anything else stays as text.
function inline(text) {
  return text
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
}

// A line in bold that ends with a colon, such as "**Stop the overruns:**", leads into what follows: it is ordinary
// text, not a heading.
function leadIn(line) {
  const bold = line.match(/^\s*\*\*([^*]+?)\*\*\s*(:?)\s*$/);
  return bold && (bold[1].endsWith(":") || bold[2]) ? `${bold[1]}${bold[2]}` : line;
}

const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
// The rows a table shows before Show all.
const TABLE_ROWS = 8;
const WORDS = /[\p{L}\p{N}]/u;

function cells(line) {
  return line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((cell) => cell.trim().replace(/^[-–—]+$/, ""));
}

// A cell of a column whose heading has no words, such as a warning sign's: its sign at the row's end, with its words,
// else the heading's, as its tooltip.
function flagCell(value, heading) {
  const sign = value.replace(/[\p{L}\p{N}][^]*$/u, "").trim();
  const words = value.slice(sign.length).trim();
  if (!value) {
    return '<td class="o_assistant_table_flag"></td>';
  }
  if (!sign) {
    return `<td class="o_assistant_table_flag text-muted">${inline(words)}</td>`;
  }
  const title = words || (WORDS.test(heading) ? heading : "");
  return `<td class="o_assistant_table_flag"${title ? ` title="${title}"` : ""}>${sign}</td>`;
}

// A table: a row of headings, a rule of dashes under it, then its rows, each cell between bars. The panel draws it as
// a grid only when every column fits at its own width; otherwise each row is a block: its first cell is its title, the
// others follow on one line when they fit and as heading: value lines when they do not, and a column whose heading has
// no words is a sign at the row's end. Past 8 rows the rest open with Show all.
function table(lines) {
  const [head, , ...rows] = lines.map(cells);
  const flags = head.map((heading) => !WORDS.test(heading));
  const headings = head.map((heading, index) =>
    flags[index] ? `<th class="o_assistant_table_flag"${heading ? ` title="${heading}"` : ""}>${heading}</th>` : `<th>${inline(heading)}</th>`
  );
  const body = rows.map((values, rowIndex) => {
    const row = head.map((heading, index) => {
      const value = values[index] ?? "";
      if (flags[index]) {
        return flagCell(value, heading);
      }
      if (!index) {
        return `<td class="o_assistant_table_title">${inline(value)}</td>`;
      }
      const empty = value ? "" : " o_assistant_table_empty";
      return `<td class="o_assistant_table_value${empty}" data-label="${heading}">${inline(value)}</td>`;
    });
    return `<tr${rowIndex >= TABLE_ROWS ? ' class="o_assistant_table_more"' : ""}>${row.join("")}</tr>`;
  });
  const more =
    rows.length > TABLE_ROWS
      ? `<button type="button" class="btn btn-link o_assistant_table_all" data-fewer="${escape(_t("Show fewer"))}">` +
        `${escape(_t("Show all %s", rows.length))}</button>`
      : "";
  return (
    `<div class="o_assistant_table"><table><thead><tr>${headings.join("")}</tr></thead>` +
    `<tbody>${body.join("")}</tbody></table>${more}</div>`
  );
}

export function renderMarkdown(source) {
  const html = [];
  // The open lists, innermost last, each with its kind and the indent of its items.
  const lists = [];
  let paragraph = [];
  let code = null;
  const closeParagraph = () => {
    if (paragraph.length) {
      html.push(`<p>${paragraph.map(inline).join("<br/>")}</p>`);
      paragraph = [];
    }
  };
  const closeLists = (indent = -1) => {
    while (lists.length && lists.at(-1).indent > indent) {
      html.push(`</li></${lists.pop().kind}>`);
    }
  };
  const lines = escape(source).split("\n");
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (code === null && TABLE_ROW.test(line) && TABLE_RULE.test(lines[index + 1] || "")) {
      closeParagraph();
      closeLists();
      let end = index + 2;
      while (end < lines.length && TABLE_ROW.test(lines[end])) {
        end++;
      }
      html.push(table(lines.slice(index, end)));
      index = end - 1;
      continue;
    }
    if (code !== null) {
      if (line.trim().startsWith("```")) {
        html.push(`<pre><code>${code.join("\n")}</code></pre>`);
        code = null;
      } else {
        code.push(line);
      }
      continue;
    }
    const indent = line.match(/^\s*/)[0].length;
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    const numbered = line.match(/^\s*(\d+)[.)]\s+(.*)$/);
    if (line.trim().startsWith("```")) {
      closeParagraph();
      closeLists();
      code = [];
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      closeParagraph();
      closeLists();
      html.push("<hr/>");
    } else if (heading && !heading[2].trim().endsWith(":")) {
      closeParagraph();
      closeLists();
      html.push(`<h6 class="fw-bold mt-2">${inline(heading[2])}</h6>`);
    } else if (bullet || numbered) {
      closeParagraph();
      closeLists(indent);
      const kind = bullet ? "ul" : "ol";
      const open = lists.at(-1);
      if (open?.indent === indent && open.kind === kind) {
        html.push("</li>");
      } else {
        if (open?.indent === indent) {
          html.push(`</li></${lists.pop().kind}>`);
        }
        html.push(kind === "ol" ? `<ol start="${numbered[1]}">` : "<ul>");
        lists.push({ kind, indent });
      }
      html.push(`<li>${inline(bullet ? bullet[1] : numbered[2])}`);
    } else if (!line.trim()) {
      // A blank line ends a paragraph; a list goes on until a line that is not part of it.
      closeParagraph();
    } else if (lists.length && indent > 0) {
      html.push(`<br/>${inline(line.trim())}`);
    } else {
      closeLists();
      paragraph.push(leadIn(heading ? heading[2] : line));
    }
  }
  if (code !== null) {
    html.push(`<pre><code>${code.join("\n")}</code></pre>`);
  }
  closeParagraph();
  closeLists();
  return markup(html.join(""));
}
