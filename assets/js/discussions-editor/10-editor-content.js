/**
 * @module  10-editor-content.js
 * @about   Модуль отображения содержимого Editor.
 * @purpose Создаёт блоки редактирования и предпросмотра, загружает и отображает содержимое Markdown-файлов.
 * @author  EastLab
 * @version 1.0.0
 */

function decodeEditorManifestContent(encoded) {
  const binary = atob(String(encoded || "").replace(/\s/g, ""));
  const bytes = Uint8Array.from(binary, char => char.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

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
    "Markdown текущий",
    "editor-content-current",
    true
  ));
  block.appendChild(createEditorContentField(
    "Markdown обработаный",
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

function appendEditorServicePreviewBlock() {
  const parametersBlock = document.getElementById("editor-parameters-block");
  const serviceBlock = document.getElementById("editor-service-block");
  if (!parametersBlock || !serviceBlock) return;

  const block = document.createElement("div");
  block.id = "editor-content-block";
  block.className = "block margin-top-15";

  const heading = document.createElement("h3");
  heading.className = "section-title-clean";
  heading.textContent = "3. Предпросмотр";
  block.appendChild(heading);

  block.appendChild(createEditorContentField(
    "Содержимое файла",
    "editor-content-service-preview",
    true
  ));

  parametersBlock.parentNode.insertBefore(block, serviceBlock);
}

async function loadEditorServicePreview(path) {
  if (!path) return;
  removeEditorContentBlock();
  appendEditorServicePreviewBlock();

  const field = document.getElementById("editor-content-service-preview");
  const processStartedAt = Date.now();
  showNotify("Загрузка файла...", "success");

  try {
    const file = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        path.split("/").map(encodeURIComponent).join("/") + "?ref=main&_=" + Date.now(),
      {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json"
      }
    );
    const markdown = decodeEditorManifestContent(file.content);
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));

    const select = document.getElementById("editor-field-service-file");
    if (!field || select?.value !== path || !document.getElementById("editor-content-service-preview")) return;
    field.value = markdown;
    field.disabled = false;
    showNotify("Файл загружен", "success");
    setTimeout(() => {
      const currentMessage = document.querySelector(
        "#notification .notify-flex-content span"
      )?.textContent || "";
      if (currentMessage !== "Файл загружен") return;
      const teacher = localStorage.getItem("github_discussions_editor_logged_user");
      if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
    }, 2000);
  } catch (error) {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (document.getElementById("editor-field-service-file")?.value !== path) return;
    if (field) {
      field.value = "";
      field.disabled = true;
    }
    showNotify(error.message || "Файл не загружен", "error");
  }
}

function loadEditorContentSections(markdown) {
  const current = findEditorMarkdownSection(markdown, "Markdown текущий");
  const formatted = findEditorMarkdownSection(markdown, "Markdown обработаный");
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
    "Markdown текущий",
    "editor-content-current",
    true
  ));

  parametersBlock.parentNode.insertBefore(block, formatBlock);
}

function loadEditorFormatContent(markdown) {
  const current = findEditorMarkdownSection(markdown, "Markdown текущий");
  const currentField = document.getElementById("editor-content-current");
  if (!currentField) {
    throw new Error("Не удалось открыть текущий Markdown комментария.");
  }
  currentField.value = current.content;
  currentField.disabled = false;
}

