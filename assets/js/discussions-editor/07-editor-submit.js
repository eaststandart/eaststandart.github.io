/**
 * @module  04-editor-submit.js
 * @about   Модуль отправки запросов Редактора дискуссий.
 * @purpose Формирует JSON-запрос выбранного режима и сохраняет его в _input репозитория Редактора через GitHub Contents API.
 * @author  EastLab
 * @version 1.0.0
 */

const editorRequestOwner = "eaststandart";
const editorRequestRepository = "eastlab-discussions-editor";

const editorRequestButton = document.getElementById("submit-btn");
if (editorRequestButton) {
  editorRequestButton.addEventListener("click", submitEditorRequest);
}

function collectEditorRequestParameters() {
  const containers = [
    document.getElementById("editor-reference-container"),
    document.getElementById("request-form-container")
  ];
  const parameters = {};
  containers.forEach(container => container.querySelectorAll("[name]").forEach(field => {
    if (field.disabled) return;
    const value = String(field.value ?? "").trim();
    if (value !== "" || field.name === "replacement_text") {
      parameters[field.name] = value;
    }
  }));
  return parameters;
}

function encodeEditorRequest(content) {
  return btoa(unescape(encodeURIComponent(content)));
}

async function submitEditorRequest() {
  if (
    selectedEditorGroup === "service" &&
    selectedEditorMode === "service" &&
    document.getElementById("editor-field-service-cleanup")?.checked
  ) {
    return submitEditorServiceCleanup();
  }
  if (selectedEditorGroup === "service" && selectedEditorMode === "service") {
    const fullCleanup = document.getElementById("editor-field-service-cleanup")?.checked === true;
    return submitEditorServiceCleanup(fullCleanup);
  }
  const readCommentRequested = selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    document.getElementById("editor-field-format-read-comment")?.checked === true;
  if (selectedEditorGroup === "publication" && selectedEditorMode === "publish") {
    return submitEditorPublishManifest();
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-format-cleanup")?.checked
  ) {
    return submitEditorFormatFolderCleanup();
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-format-delete")?.checked
  ) {
    return submitEditorFormatManifestDelete();
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-format-target")?.checked !== selectedEditorFormatTargetIncluded
  ) {
    return submitEditorFormatTarget();
  }
  const button = document.getElementById("submit-btn");
  if (!button || button.disabled || window.editorOperationLocked) return;
  if (!accessToken) {
    showNotify("Нет активного токена", "error");
    return;
  }
  if (!selectedEditorGroup || !selectedEditorMode) {
    showNotify("Выберите группу и режим работы", "error");
    return;
  }
  const formContainers = [
    document.getElementById("editor-reference-container"),
    document.getElementById("request-form-container")
  ];
  const invalidField = formContainers.map(container => container.querySelector(":invalid")).find(Boolean);
  if (invalidField) {
    invalidField.reportValidity();
    return;
  }
  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (!teacher) {
    showNotify("Преподаватель не определён", "error");
    return;
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-value")?.value === "targets"
  ) {
    try {
      const configPath = "_data/discussions-editor-" + teacher + ".yml";
      const configFile = await fetchEditorManifestJson(
        "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
          configPath + "?ref=main&_=" + Date.now(),
        {
          Authorization: "Bearer " + accessToken,
          Accept: "application/vnd.github+json"
        }
      );
      const targets = parseEditorFormatTargets(
        decodeEditorManifestContent(configFile.content)
      );
      if (!targets.length) {
        showNotify("Цель не обнаружена", "error");
        return;
      }
    } catch (error) {
      showNotify(error.message || "Настройки не загружены", "error");
      return;
    }
  }
  const parameters = collectEditorRequestParameters();
  const requestGroup = selectedEditorGroup;
  const previewRequested = selectedEditorGroup === "replacer" &&
    document.getElementById("editor-field-replacer-preview")?.checked === true;
  const mapRequested = selectedEditorGroup === "replacer" &&
    document.getElementById("editor-field-replacer-map")?.checked === true;
  const requestMode = readCommentRequested
    ? "read-comment"
    : mapRequested
      ? "mapper"
      : previewRequested
        ? "preview"
        : selectedEditorMode;
  if (parameters.comment_id && (!parameters.discussion_number || !/^\d+$/.test(parameters.discussion_number))) {
    showNotify("Укажите номер обсуждения", "error");
    return;
  }
  const supportedRequest =
    selectedEditorGroup === "replacer" ||
    (selectedEditorGroup === "editor" && selectedEditorMode === "format");
  if (!supportedRequest) {
    showNotify("Режим не поддерживается", "error");
    return;
  }
   const requestUrl = "https://api.github.com/repos/" + editorRequestOwner + "/" +
    editorRequestRepository + "/contents/_input";
  setEditorFormLock(true);
  const processStartedAt = Date.now();
  showNotify("Запрос отправляется...", "success");
  let requestSent = false;
  try {
    let timestamp = Math.floor(Date.now() / 1000);
    let response = null;
    for (let attempt = 0; attempt < 5; attempt++) {
      const request = { timestamp, teacher, group: requestGroup, mode: requestMode, parameters };
      const requestIdentifiers = requestMode === "read-comment"
        ? parameters.discussion_number + "-" + parameters.comment_id + "-"
        : selectedEditorGroup === "replacer" ||
          (selectedEditorGroup === "editor" && selectedEditorMode === "format" && parameters.scope === "custom")
          ? [
              parameters.discussion_number,
              parameters.comment_id
            ].filter(Boolean).join("-") +
            (
              parameters.discussion_number || parameters.comment_id
                ? "-"
                : ""
            )
          : requestMode === "mapper" && parameters.discussion_number
            ? parameters.discussion_number + "-"
            : "";
      const filename = "request-" + requestGroup + "-" +
        requestMode + "-" + requestIdentifiers + timestamp + "-" + teacher + ".json";
      response = await fetch(requestUrl + "/" + filename, {
        method: "PUT",
        headers: {
          Authorization: "Bearer " + accessToken,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          message: "Discussions Editor " + filename,
          content: encodeEditorRequest(JSON.stringify(request, null, 2)),
          branch: "main"
        })
      });
      if (response.ok) break;
      if (response.status !== 409) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.message || "Ошибка GitHub API: HTTP " + response.status);
      }
      timestamp++;
      response = null;
    }
    if (!response || !response.ok) {
      throw new Error("Файл не создан");
    }
    showNotify("Запрос отправлен", "success");
    requestSent = true;
  } catch (error) {
    console.error("[DISCUSSIONS EDITOR] Ошибка отправки запроса:", error);
    const errorMessage = error instanceof TypeError && error.message === "Failed to fetch"
      ? "Запрос не отправлен"
      : error.message || "Запрос не отправлен";
    showNotify(errorMessage, "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (requestSent) {
      await finishEditorFormOperation(
        selectedEditorGroup === "replacer" ||
        (selectedEditorGroup === "editor" && selectedEditorMode === "format")
      );
    } else {
      setEditorFormLock(false);
    }
  }
}
