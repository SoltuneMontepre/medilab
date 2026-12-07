import { markup } from "@odoo/owl";

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function escape(text) {
  return text.replace(/[&<>"']/g, (character) => ENTITIES[character]);
}

// The Markdown the model writes, as safe HTML: the text is escaped first, then headings, lists, code blocks, bold,
// italics and web links are turned into tags. Inline code is plain text, as it reads as technical; a record's code in it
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
  for (const line of escape(source).split("\n")) {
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
