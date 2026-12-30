/**
 * @module  05-editor-content.js
 * @about   Модуль интерфейса редактирования содержимого подготовленной дискуссии.
 * @purpose Создаёт блок редактирования и управляет отображением двух текстовых полей.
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
    "После обработки",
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

function loadEditorContentSections(markdown) {
  const current = findEditorMarkdownSection(markdown, "Текущее отображение");
  const formatted = findEditorMarkdownSection(markdown, "После обработки");
  const currentField = document.getElementById("editor-content-current");
  const formattedField = document.getElementById("editor-content-after-formatting");

  if (!currentField || !formattedField) {
    throw new Error("Ошибка открытия поля");
  }

  currentField.value = current.content;
  currentField.disabled = false;
  formattedField.value = formatted.content;
  formattedField.disabled = false;
}



function appendEditorFormatContentBlock() {
  const parametersBlock = document.getElementById("editor-parameters-block");
  const formatBlock = document.getElementById("editor-format-block");
  if (!parametersBlock || !formatBlock) return;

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

  parametersBlock.parentNode.insertBefore(block, formatBlock);
}

function loadEditorFormatContent(markdown) {
  const current = findEditorMarkdownSection(markdown, "Текущее отображение");
  const currentField = document.getElementById("editor-content-current");
  if (!currentField) {
    throw new Error("Не удалось открыть текущее отображение комментария.");
  }
  currentField.value = current.content;
  currentField.disabled = false;
}
