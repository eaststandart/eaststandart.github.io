/**
 * @module  07-editor-markdown.js
 * @about   Модуль разбора структуры Markdown-файлов Editor.
 * @purpose Разбор Front Matter и разделов содержимого, извлечение и точечная замена текста.
 * @author  EastLab
 * @version 1.0.0
 */

function parseEditorManifestFrontMatter(markdown) {
  const match = markdown.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);
  if (!match) {
    throw new Error("Frontmatter отсутствует");
  }

  const values = {};
  match[1].split(/\r?\n/).forEach(line => {
    const separator = line.indexOf(":");
    if (separator === -1) return;
    const key = line.slice(0, separator).trim();
    const value = line.slice(separator + 1).trim().replace(/^["'](.*)["']$/, "$1");
    values[key] = value;
  });

  return { content: match[1], values };
}

function findEditorMarkdownSection(markdown, title) {
  const headingNames = {
    "Markdown текущий": ["Markdown текущий", "Текущее отображение"],
    "Markdown обработаный": ["Markdown обработаный", "После обработки"]
  };
  const names = headingNames[title] || [title];
  const headingPattern = new RegExp("^(?:### " + names.join("|### ") + ")[ \\t]*$", "m");
  const heading = headingPattern.exec(markdown);
  if (!heading) {
    throw new Error("Раздел «" + title + "» не найден");
  }

  const sectionStart = heading.index + heading[0].length;
  const nextHeading = title === "Markdown текущий"
    ? /^### (?:Markdown обработаный|После обработки)[ \t]*$/m.exec(markdown.slice(sectionStart))
    : null;
  const sectionEnd = nextHeading
    ? sectionStart + nextHeading.index
    : markdown.length;
  const section = markdown.slice(sectionStart, sectionEnd);
  const codeBlock = section.match(/^[ \t]*```markdown[ \t]*\r?\n([\s\S]*?)\r?\n[ \t]*```[ \t]*/m);

  if (!codeBlock) {
    if (title === "Markdown обработаный" && !section.trim()) {
      return {
        content: "",
        contentStart: sectionStart,
        contentEnd: sectionEnd,
        blockStart: sectionStart,
        blockEnd: sectionEnd,
        blockMissing: true
      };
    }
    throw new Error("Блок Markdown не найден.");
  }

  const contentStart = sectionStart + codeBlock.index + codeBlock[0].indexOf(codeBlock[1]);
  return {
    content: codeBlock[1],
    contentStart,
    contentEnd: contentStart + codeBlock[1].length,
    blockStart: sectionStart + codeBlock.index,
    blockEnd: sectionStart + codeBlock.index + codeBlock[0].length
  };
}

function replaceEditorFormattedContent(markdown, content) {
  const section = findEditorMarkdownSection(markdown, "Markdown обработаный");
  const value = String(content);

  const newline = markdown.includes("\r\n") ? "\r\n" : "\n";
  const before = markdown.slice(0, section.blockStart)
    .replace(/[ \t]*(?:\r?\n[ \t]*)+$/, "");
  const after = markdown.slice(section.blockEnd)
    .replace(/^(?:[ \t]*\r?\n)*[ \t]*/, "");

  if (!value.trim()) {
    return before + newline + newline + after;
  }

  if (section.blockMissing) {
    return before + newline + newline +
      "```markdown" + newline +
      value + newline +
      "```" + newline + newline +
      after;
  }

  return markdown.slice(0, section.contentStart) +
    value +
    markdown.slice(section.contentEnd);
}
