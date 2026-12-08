import { markup } from "@odoo/owl";

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function escape(text) {
  return text.replace(/[&<>"']/g, (character) => ENTITIES[character]);
}

// The Markdown the model writes, as safe HTML: the text is escaped first, then headings, lists, tables, code blocks,
// bold, italics and web links are turned into tags. Inline code is plain text, as it reads as technical; a record's
// code in it still becomes its chip. Anything else stays as text.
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

function cells(line) {
  return line.trim().replace(/^\||\|$/g, "").split("|").map((cell) => inline(cell.trim()));
}

// A table: a row of headings, a rule of dashes under it, then its rows, each cell between bars. It scrolls sideways
// when it is wider than the panel.
function table(lines) {
  const [head, , ...rows] = lines.map(cells);
  const row = (values, tag) => `<tr>${values.map((value) => `<${tag}>${value}</${tag}>`).join("")}</tr>`;
  return (
    `<div class="o_assistant_table"><table><thead>${row(head, "th")}</thead>` +
    `<tbody>${rows.map((values) => row(head.map((_, index) => values[index] ?? ""), "td")).join("")}</tbody></table></div>`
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
