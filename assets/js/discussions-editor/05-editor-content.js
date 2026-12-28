/**
 * @module  05-editor-content.js
 * @about   Модуль редактирования содержимого подготовленной дискуссии.
 * @purpose Загружает и сохраняет разделы «Текущее отображение» и «После форматирования».
 * @author  EastLab
 * @version 1.0.0
 */

function appendEditorContentBlock() {
  const parametersBlock = document.getElementById("editor-parameters-block");
  const publishBlock = document.getElementById("editor-publish-block");
  if (!parametersBlock || !publishBlock) return;

  const block = document.createElement("div");
  block.id = "editor-content-block";
  block.className = "block margin-top-15";

  const heading = document.createElement("h3");
  heading.className = "section-title-clean";
  heading.textContent = "3. Редактирование";
  block.appendChild(heading);

  block.appendChild(createEditorContentField(
    "Текущее отображение",
    "editor-content-current",
    true
  ));
  block.appendChild(createEditorContentField(
    "После форматирования",
    "editor-content-after-formatting",
    false
  ));

  parametersBlock.parentNode.insertBefore(block, publishBlock);
}

function createEditorContentField(labelText, id, readOnly) {
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field editor-content-field";

  const label = document.createElement("label");
  label.htmlFor = id;
  label.textContent = labelText;
  wrapper.appendChild(label);

  const textarea = document.createElement("textarea");
  textarea.id = id;
  textarea.name = id;
  textarea.rows = 12;
  textarea.readOnly = readOnly;
  textarea.disabled = true;
  wrapper.appendChild(textarea);

  return wrapper;
}

function removeEditorContentBlock() {
  document.getElementById("editor-content-block")?.remove();
}

function clearEditorContentSections() {
  const current = document.getElementById("editor-content-current");
  const formatted = document.getElementById("editor-content-after-formatting");
  if (current) {
    current.value = "";
    current.disabled = true;
  }
  if (formatted) {
    formatted.value = "";
    formatted.disabled = true;
  }
}

function findEditorMarkdownSection(markdown, title) {
  const headingPattern = new RegExp("^### " + title + "[ \\t]*$", "m");
  const heading = headingPattern.exec(markdown);
  if (!heading) {
    throw new Error("В выбранном файле не найден раздел «" + title + "».");
  }

  const sectionStart = heading.index + heading[0].length;
  const nextHeading = title === "Текущее отображение"
    ? /^### После форматирования[ \t]*$/m.exec(markdown.slice(sectionStart))
    : null;
  const sectionEnd = nextHeading
    ? sectionStart + nextHeading.index
    : markdown.length;
  const section = markdown.slice(sectionStart, sectionEnd);
  const codeBlock = section.match(/^[ \t]*\`\`\`markdown[ \t]*\r?\n([\s\S]*?)\r?\n[ \t]*\`\`\`[ \t]*/m);

  if (!codeBlock) {
    throw new Error("В разделе «" + title + "» не найден блок Markdown.");
  }

  const contentStart = sectionStart + codeBlock.index + codeBlock[0].indexOf(codeBlock[1]);
  return {
    content: codeBlock[1],
    contentStart,
    contentEnd: contentStart + codeBlock[1].length
  };
}

function loadEditorContentSections(markdown) {
  const current = findEditorMarkdownSection(markdown, "Текущее отображение");
  const formatted = findEditorMarkdownSection(markdown, "После форматирования");
  const currentField = document.getElementById("editor-content-current");
  const formattedField = document.getElementById("editor-content-after-formatting");

  if (!currentField || !formattedField) {
    throw new Error("Не удалось открыть поля редактирования содержимого.");
  }

  currentField.value = current.content;
  currentField.disabled = false;
  formattedField.value = formatted.content;
  formattedField.disabled = false;
}

function replaceEditorFormattedContent(markdown, content) {
  const section = findEditorMarkdownSection(markdown, "После форматирования");
  return markdown.slice(0, section.contentStart) +
    String(content) +
    markdown.slice(section.contentEnd);
}
