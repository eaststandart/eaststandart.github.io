/**
 * @module  03-editor-form.js
 * @about   Модуль выбора групп, режимов и построения формы Редактора дискуссий.
 * @purpose Отображение параметров выбранного режима по входным параметрам существующих workflow.
 * @author  EastLab
 * @version 1.0.0
 */

const editorModeDefinitions = {
  replacer: [
    { value: "preview", label: "preview" },
    { value: "replace", label: "replace" }
  ],
  utility: [
    { value: "build-map", label: "build-map" },
    { value: "read-comment", label: "read-comment" }
  ],
  editor: [
    { value: "format", label: "format" },
    { value: "publish", label: "publish" }
  ]
};

let selectedEditorGroup = "";
let selectedEditorMode = "";
let selectedEditorPublishManifest = null;
let editorPublishBaselinePublished = false;
let editorPublishBotBeforeDelete = null;

function initDiscussionsEditor() {
  document.querySelectorAll("#editor-groups-container .btn-day").forEach(button => {
    button.disabled = Boolean(window.editorFormLocked);
  });
  const submitButton = document.getElementById("submit-btn");
  if (submitButton) submitButton.disabled = true;
}

function selectEditorGroup(group) {
  if (!editorModeDefinitions[group]) return;
  selectedEditorGroup = group;
  selectedEditorMode = "";

  document.getElementById("editor-mode-block").classList.remove("hidden");
  document.getElementById("editor-parameters-block").classList.remove("hidden");

  document.querySelectorAll("#editor-groups-container .btn-day").forEach(button => {
    button.classList.remove("active");
  });
  const activeGroupButton = document.getElementById("btn-editor-group-" + group);
  if (activeGroupButton) activeGroupButton.classList.add("active");

  const modeSelect = document.getElementById("editor-mode");
  modeSelect.innerHTML = '<option value="" disabled selected>Выберите режим</option>';
  modeSelect.classList.add("is-placeholder");
  editorModeDefinitions[group].forEach(mode => {
    const option = document.createElement("option");
    option.value = mode.value;
    option.textContent = mode.label;
    modeSelect.appendChild(option);
  });
  modeSelect.disabled = false;

  restoreEditorSubmitButton();
  document.getElementById("request-form-container").innerHTML = "";
  document.getElementById("submit-btn").disabled = true;
}

function selectEditorMode(mode) {
  const modes = editorModeDefinitions[selectedEditorGroup] || [];
  if (!modes.some(item => item.value === mode)) return;
  selectedEditorMode = mode;
  const modeSelect = document.getElementById("editor-mode");
  modeSelect.classList.remove("is-placeholder");

  document.querySelectorAll("#editor-modes-container .editor-choice").forEach(button => {
    button.classList.remove("active");
  });
  const activeModeButton = document.getElementById("btn-editor-mode-" + mode);
  if (activeModeButton) activeModeButton.classList.add("active");

  renderEditorModeFields(mode);
  updateEditorSubmitAvailability();
}

function createEditorField(label, name, type, options) {
  type = type || "text";
  options = options || {};
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const fieldLabel = document.createElement("label");
  fieldLabel.htmlFor = "editor-field-" + name;
  fieldLabel.textContent = label;
  wrapper.appendChild(fieldLabel);

  let field;
  if (type === "textarea") {
    field = document.createElement("textarea");
  } else if (type === "select") {
    field = document.createElement("select");
    (options.choices || []).forEach(choice => {
      const option = document.createElement("option");
      option.value = choice.value;
      option.textContent = choice.label;
      field.appendChild(option);
    });
  } else {
    field = document.createElement("input");
    field.type = type;
  }

  field.id = "editor-field-" + name;
  field.name = name;
  field.placeholder = options.placeholder || "";
  field.required = Boolean(options.required);
  if (options.defaultValue !== undefined) field.value = options.defaultValue;
  wrapper.appendChild(field);
  return wrapper;
}

function createEditorInlineSelectField(options) {
  options = options || {};
  const field = document.createElement("select");
  field.id = "editor-field-" + options.name;
  field.name = options.name;
  field.required = Boolean(options.required);
  field.classList.add("header-label-spacer");

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = options.placeholder;
  placeholder.disabled = true;
  placeholder.selected = !options.defaultValue;
  field.appendChild(placeholder);

  (options.choices || []).forEach(choice => {
    const option = document.createElement("option");
    option.value = choice.value;
    option.textContent = choice.label;
    field.appendChild(option);
  });

  if (options.defaultValue) field.value = options.defaultValue;
  else field.classList.add("is-placeholder");

  field.addEventListener("change", () => {
    field.classList.remove("is-placeholder");
  });
  return field;
}

function createEditorDiscussionReferenceField(options) {
  options = options || {};
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const line = document.createElement("div");
  line.className = "header-line";

  const prefix = document.createElement("span");
  prefix.className = "inline-label";
  prefix.textContent = "🗣️:";
  line.appendChild(prefix);

  const discussionField = document.createElement("input");
  discussionField.type = "text";
  discussionField.id = "editor-field-discussion_number";
  discussionField.name = "discussion_number";
  discussionField.className = "input-disc";
  discussionField.maxLength = 3;
  discussionField.placeholder = "№";
  discussionField.required = Boolean(options.required);
  line.appendChild(discussionField);

  const separator = document.createElement("span");
  separator.className = "inline-label";
  separator.textContent = "-";
  line.appendChild(separator);

  const commentField = document.createElement("input");
  commentField.type = "text";
  commentField.id = "editor-field-comment_id";
  commentField.name = "comment_id";
  commentField.className = "input-commit";
  commentField.placeholder = "коммит";
  commentField.required = Boolean(options.required);
  line.appendChild(commentField);

  if (options.readOnly) {
    discussionField.disabled = true;
    commentField.disabled = true;
  }

  if (options.dateField) {
    const dateField = document.createElement("input");
    dateField.type = "text";
    dateField.id = "editor-field-date";
    dateField.name = "date";
    dateField.className = "input-date header-label-spacer";
    dateField.maxLength = 10;
    dateField.placeholder = "YYYY-MM-DD";
    line.appendChild(dateField);
  }

  if (options.includeTextMode) {
    line.appendChild(createEditorInlineSelectField({
      name: "text_mode",
      placeholder: "формат",
      required: true,
      choices: [
        { value: "string", label: "string" },
        { value: "multiline", label: "multiline" }
      ]
    }));
  }

  if (options.selector) {
    line.appendChild(createEditorInlineSelectField(options.selector));
  }

  wrapper.appendChild(line);
  return wrapper;
}

function appendEditorFields(fields) {
  const container = document.getElementById("request-form-container");
  container.innerHTML = "";
  fields.forEach(field => {
    if (field.type === "discussion-reference") {
      container.appendChild(createEditorDiscussionReferenceField(field.options));
      return;
    }
    container.appendChild(createEditorField(
      field.label, field.name, field.type, field.options
    ));
  });
}

function renderEditorModeFields(mode) {
  restoreEditorSubmitButton();
  const commonFields = [
    { type: "discussion-reference", options: { includeTextMode: true } },
    { label: "Искомый текст", name: "search_text", type: "textarea" }
  ];

  const forms = {
    preview: commonFields,
    replace: commonFields.concat([
      { label: "Текст для замены", name: "replacement_text", type: "textarea", options: { required: true } }
    ]),
    "build-map": commonFields,
    "read-comment": [
      { type: "discussion-reference", options: { required: true } }
    ],
    format: [
      { type: "discussion-reference", options: {
        selector: {
          name: "scope",
          placeholder: "область",
          defaultValue: "targets",
          choices: [
            { value: "targets", label: "targets" },
            { value: "custom", label: "custom" }
          ]
        }
      }}
    ],
    publish: []
  };

  if (mode === "publish") {
    appendEditorFields([
      { type: "discussion-reference", options: { dateField: true, readOnly: true } }
    ]);
    appendEditorPublishManifestField();
    appendEditorPublishFlags();
    appendEditorContentBlock();
    setEditorPublishDefaultDate();
    document.getElementById("editor-field-date")?.addEventListener("input", updateEditorPublishButton);
    document.getElementById("editor-field-date")?.addEventListener("change", updateEditorPublishButton);
    updateEditorPublishButton();
    loadEditorPublishManifests();
    document.getElementById("submit-btn").disabled = true;
    return;
  }
  appendEditorFields(forms[mode] || []);

  if (["preview", "replace", "build-map"].includes(mode)) {
    const searchTextField = document.getElementById("editor-field-search_text");
    searchTextField.required = true;
    const textModeField = document.getElementById("editor-field-text_mode");
    const textFields = [
      document.getElementById("editor-field-search_text"),
      document.getElementById("editor-field-replacement_text")
    ].filter(Boolean);
    const updateTextPlaceholders = () => {
      const placeholder = textModeField.value === "string"
        ? "Введите текст в строку"
        : textModeField.value === "multiline"
          ? "Введите текст абзацем"
          : "";
      textFields.forEach(field => field.placeholder = placeholder);
    };
    textModeField.addEventListener("change", updateTextPlaceholders);
    updateTextPlaceholders();
  }

  if (mode === "format") {
    const scopeField = document.getElementById("editor-field-scope");
    scopeField.addEventListener("change", updateFormatScopeFields);
    updateFormatScopeFields();
  }

  const requestForm = document.getElementById("request-form-container");
  requestForm.querySelectorAll("input, select, textarea").forEach(field => {
    field.addEventListener("input", updateEditorSubmitAvailability);
    field.addEventListener("change", updateEditorSubmitAvailability);
  });
  updateEditorSubmitAvailability();
}

function updateFormatScopeFields() {
  const scope = document.getElementById("editor-field-scope").value;
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");

  const useTargets = scope === "targets";
  discussionField.required = false;
  commentField.required = false;
  discussionField.disabled = useTargets;
  commentField.disabled = useTargets;

  if (useTargets) {
    discussionField.value = "";
    commentField.value = "";
  }
  updateEditorSubmitAvailability();
}


function appendEditorPublishManifestField() {
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const select = document.createElement("select");
  select.id = "editor-field-manifest";
  select.name = "manifest";
  select.classList.add("is-placeholder");

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Загрузка дискуссий...";
  placeholder.disabled = true;
  placeholder.selected = true;
  select.appendChild(placeholder);

  select.addEventListener("change", () => {
    select.classList.remove("is-placeholder");
    loadEditorPublishManifest(select.value);
  });

  document.getElementById("request-form-container").appendChild(wrapper);
  wrapper.appendChild(select);
}

function appendEditorPublishFlags() {
  const block = document.createElement("div");
  block.id = "editor-publish-block";
  block.className = "block margin-top-15 publish-block";

  const publishLabel = document.createElement("div");
  publishLabel.className = "publish-option";

  const publishFlag = document.createElement("input");
  publishFlag.type = "checkbox";
  publishFlag.id = "editor-field-published";
  publishFlag.name = "published";
  publishFlag.disabled = true;
  publishLabel.appendChild(publishFlag);

  const publishText = document.createElement("span");
  publishText.id = "editor-publish-label-text";
  publishText.textContent = "Опубликовать";
  publishLabel.appendChild(publishText);

  const botLabel = document.createElement("span");
  botLabel.className = "publish-bot-option";

  const botFlag = document.createElement("input");
  botFlag.type = "checkbox";
  botFlag.id = "editor-field-publish_as_bot";
  botFlag.name = "publish_as_bot";
  botFlag.disabled = true;
  botLabel.appendChild(botFlag);

  const botText = document.createElement("span");
  botText.textContent = "🤖";
  botLabel.appendChild(botText);

  const deleteLabel = document.createElement("span");
  deleteLabel.className = "publish-draft-option";
  deleteLabel.title = "Удалить файл";
  const deleteFlag = document.createElement("input");
  deleteFlag.type = "checkbox";
  deleteFlag.id = "editor-field-delete-manifest";
  deleteFlag.name = "delete_manifest";
  deleteFlag.disabled = true;
  deleteLabel.appendChild(deleteFlag);
  const deleteText = document.createElement("span");
  deleteText.textContent = "🗑️";
  deleteLabel.appendChild(deleteText);

  publishLabel.appendChild(botLabel);
  publishLabel.appendChild(deleteLabel);
  block.appendChild(publishLabel);

  publishFlag.addEventListener("change", () => {
    if (publishFlag.checked) deleteFlag.checked = false;
    updateEditorPublishButton();
  });
  botFlag.addEventListener("change", updateEditorPublishButton);
  deleteFlag.addEventListener("change", () => {
    const botFlag = document.getElementById("editor-field-publish_as_bot");
    if (deleteFlag.checked) {
      publishFlag.checked = false;
      editorPublishBotBeforeDelete = botFlag?.checked ?? false;
      if (botFlag) botFlag.checked = false;
    } else {
      publishFlag.checked = editorPublishBaselinePublished;
      if (botFlag && editorPublishBotBeforeDelete !== null) {
        botFlag.checked = editorPublishBotBeforeDelete;
      }
      editorPublishBotBeforeDelete = null;
    }
    updateEditorPublishButton();
  });

  const parametersBlock = document.getElementById("editor-parameters-block");
  const submitButton = document.getElementById("submit-btn");
  submitButton.className = "btn";
  parametersBlock.parentNode.insertBefore(block, parametersBlock.nextSibling);
  block.appendChild(submitButton);
}

function restoreEditorSubmitButton() {
  removeEditorContentBlock();
  const parametersBlock = document.getElementById("editor-parameters-block");
  const requestForm = document.getElementById("request-form-container");
  const publishBlock = document.getElementById("editor-publish-block");
  const submitButton = document.getElementById("submit-btn");

  if (publishBlock) {
    if (submitButton && publishBlock.contains(submitButton)) {
      publishBlock.removeChild(submitButton);
    }
    publishBlock.remove();
  }
  if (submitButton) {
    submitButton.className = "btn-big btn-save";
    submitButton.textContent = selectedEditorMode === "publish"
      ? "Сохранить параметры"
      : "Отправить запрос";
    submitButton.classList.remove("is-delete-requested", "is-publish-requested");
  }
  if (parametersBlock && requestForm && submitButton) {
    parametersBlock.insertBefore(submitButton, requestForm.nextSibling);
  }
}

function setEditorPublishDefaultDate() {
  const dateField = document.getElementById("editor-field-date");
  if (!dateField) return;

  const today = new Date();
  const offset = today.getTimezoneOffset();
  dateField.value = new Date(today.getTime() - offset * 60000)
    .toISOString()
    .split("T")[0];
}

async function loadEditorPublishManifests() {
  const select = document.getElementById("editor-field-manifest");
  if (!select) return;
  selectedEditorPublishManifest = null;

  try {
    const response = await fetch(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/_discussions/editor/prepublish?ref=main",
      {
        headers: {
          Authorization: "Bearer " + accessToken,
          Accept: "application/vnd.github+json"
        }
      }
    );
    if (!response.ok) {
      throw new Error("Не удалось загрузить список дискуссий (HTTP " + response.status + ").");
    }

    const files = await response.json();
    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (!teacher) throw new Error("Не удалось определить преподавателя для загрузки манифестов.");
    const suffix = "-" + teacher + ".md";
    const manifests = files.filter(file =>
      file.type === "file" && file.name.endsWith(suffix)
    );

    select.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = manifests.length
      ? "Выберите дискуссию ↓"
      : "Дискуссии не найдены";
    placeholder.disabled = true;
    placeholder.selected = true;
    select.appendChild(placeholder);

    manifests.forEach(file => {
      const option = document.createElement("option");
      option.value = file.path;
      option.textContent = file.name;
      option.dataset.sha = file.sha || "";
      select.appendChild(option);
    });

    select.disabled = manifests.length === 0;
    if (manifests.length) {
      select.classList.add("is-placeholder");
    }
  } catch (error) {
    select.innerHTML = '<option value="" selected disabled>Ошибка загрузки манифестов</option>';
    select.disabled = true;
    showNotify(error.message || "Не удалось загрузить подготовленные манифесты.", "error");
  }
}

function decodeEditorManifestContent(encoded) {
  const binary = atob(String(encoded || "").replace(/\s/g, ""));
  const bytes = Uint8Array.from(binary, char => char.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function readEditorManifestValue(frontMatter, key) {
  const match = frontMatter.match(new RegExp("^" + key + ":\\s*(.*?)\\s*$", "m"));
  if (!match) return "";
  return match[1].replace(/^["'](.*)["']$/, "$1");
}

async function loadEditorPublishManifest(path) {
  if (!path) return;
  clearEditorContentSections();
  selectedEditorPublishManifest = null;
  editorPublishBotBeforeDelete = null;
  const submitButton = document.getElementById("submit-btn");
  if (submitButton) submitButton.disabled = true;
  ["published", "publish_as_bot", "delete-manifest"].forEach(name => {
    const flag = document.getElementById("editor-field-" + name);
    if (flag) flag.disabled = true;
  });

  try {
    const response = await fetch(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        path.split("/").map(encodeURIComponent).join("/") + "?ref=main",
      {
        headers: {
          Authorization: "Bearer " + accessToken,
          Accept: "application/vnd.github+json"
        }
      }
    );
    if (!response.ok) {
      throw new Error("Не удалось загрузить дискуссию (HTTP " + response.status + ").");
    }

    const file = await response.json();
    const markdown = decodeEditorManifestContent(file.content);
    const frontMatterMatch = markdown.match(/^---\s*\n([\s\S]*?)\n---/);
    if (!frontMatterMatch) {
      throw new Error("В выбранном файле не найден frontmatter.");
    }

    loadEditorContentSections(markdown);
    const frontMatter = frontMatterMatch[1];
    const dateField = document.getElementById("editor-field-date");
    const discussionField = document.getElementById("editor-field-discussion_number");
    const commentField = document.getElementById("editor-field-comment_id");

    const selectedOption = document.getElementById("editor-field-manifest")
      ?.selectedOptions?.[0];
    selectedEditorPublishManifest = {
      path,
      sha: file.sha || selectedOption?.dataset.sha || "",
      content: markdown
    };

    if (dateField) dateField.value = readEditorManifestValue(frontMatter, "date");
    if (discussionField) discussionField.value = readEditorManifestValue(frontMatter, "discussion_number");
    if (commentField) commentField.value = readEditorManifestValue(frontMatter, "discussion_comment");

    const publishFlag = document.getElementById("editor-field-published");
    const botFlag = document.getElementById("editor-field-publish_as_bot");
    const deleteFlag = document.getElementById("editor-field-delete-manifest");
    editorPublishBaselinePublished =
      readEditorManifestValue(frontMatter, "published").toLowerCase() === "true";
    if (publishFlag) {
      publishFlag.checked = editorPublishBaselinePublished;
      publishFlag.disabled = false;
    }
    if (botFlag) {
      const teacher = localStorage.getItem("github_discussions_editor_logged_user") || "";
      const canPublishAsAdmin = ["eaststandart", "EastLab"].includes(teacher);
      botFlag.checked = canPublishAsAdmin
        ? readEditorManifestValue(frontMatter, "publish_as_bot").toLowerCase() === "true"
        : true;
      botFlag.disabled = !canPublishAsAdmin;
    }
    if (deleteFlag) {
      deleteFlag.checked = false;
      deleteFlag.disabled = false;
    }
    const submitButton = document.getElementById("submit-btn");
    if (submitButton) submitButton.disabled = false;
    updateEditorPublishButton();
  } catch (error) {
    clearEditorContentSections();
    showNotify(error.message || "Не удалось прочитать дискуссию.", "error");
  }
}



function updateEditorSubmitAvailability() {
  const button = document.getElementById("submit-btn");
  const form = document.getElementById("request-form-container");
  if (!button || !form || selectedEditorMode === "publish") return;

  const invalidField = form.querySelector(":invalid");
  const discussionField = form.querySelector('[name="discussion_number"]');
  const commentField = form.querySelector('[name="comment_id"]');
  const invalidReference = commentField && commentField.value.trim() &&
    (!discussionField || !/^\d+$/.test(discussionField.value.trim()));

  button.disabled = !selectedEditorGroup || !selectedEditorMode ||
    Boolean(invalidField) || Boolean(invalidReference);
}

function updateEditorPublishButton() {
  const button = document.getElementById("submit-btn");
  const publishFlag = document.getElementById("editor-field-published");
  const deleteFlag = document.getElementById("editor-field-delete-manifest");
  if (!button || !publishFlag || !deleteFlag) return;
  const deleting = deleteFlag.checked;
  const publishing = publishFlag.checked;
  button.textContent = deleting
    ? "Удалить файл"
    : publishing
      ? "Опубликовать комментарий"
      : "Сохранить параметры";
  button.classList.toggle("is-delete-requested", deleting);
  button.classList.toggle("is-publish-requested", publishing && !deleting);
  const dateField = document.getElementById("editor-field-date");
  const date = dateField?.value.trim() || "";
  const parsedDate = new Date(date + "T00:00:00Z");
  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    !Number.isNaN(parsedDate.getTime()) && parsedDate.toISOString().slice(0, 10) === date;
  button.disabled = !selectedEditorPublishManifest || (!deleting && !validDate);
}
