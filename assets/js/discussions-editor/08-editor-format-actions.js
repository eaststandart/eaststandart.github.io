/**
 * @module  08-editor-format-actions.js
 * @about   Модуль действий режима Обработка.
 * @purpose Обновляет настройки подготовленных файлов, очищает папки и удаляет выбранные файлы.
 * @author  EastLab
 * @version 1.0.0
 */

function updateEditorFormatTargets(content, discussionNumber, commentId, action) {
  const newline = content.includes("\r\n") ? "\r\n" : "\n";
  const lines = content.split(/\r?\n/);
  const targetsIndex = lines.findIndex(line => /^    targets:[ \t]*(?:\[\])?[ \t]*$/.test(line));
  if (targetsIndex === -1) {
    throw new Error("В настройках преподавателя отсутствует config.format.targets.");
  }

  let sectionEnd = lines.findIndex((line, index) =>
    index > targetsIndex && /^  [^ \t#][^:]*:[ \t]*(?:#.*)?$/.test(line)
  );
  if (sectionEnd === -1) sectionEnd = lines.length;

  const entries = [];
  for (let index = targetsIndex + 1; index < sectionEnd; index++) {
    const match = lines[index].match(/^      - discussion_number:[ \t]*(\d+)[ \t]*$/);
    if (!match) continue;
    const commentLine = lines[index + 1] || "";
    const commentMatch = commentLine.match(/^        comment_id:[ \t]*(\d+)[ \t]*$/);
    if (!commentMatch) {
      throw new Error("Не удалось разобрать элемент config.format.targets.");
    }
    entries.push({
      discussionNumber: Number(match[1]),
      commentId: Number(commentMatch[1]),
      start: index
    });
    index++;
  }

  const existing = entries.find(entry =>
    entry.discussionNumber === discussionNumber && entry.commentId === commentId
  );

  if (action === "add") {
    if (existing) return content;
    lines[targetsIndex] = "    targets:";
    let insertAt = sectionEnd;
    while (insertAt > targetsIndex + 1 && !lines[insertAt - 1].trim()) {
      insertAt--;
    }
    lines.splice(
      insertAt,
      0,
      "      - discussion_number: " + discussionNumber,
      "        comment_id: " + commentId
    );
  } else if (action === "remove") {
    if (!existing) return content;
    lines.splice(existing.start, 2);
    if (entries.length === 1) {
      lines[targetsIndex] = "    targets: []";
    }
  } else {
    throw new Error("Неизвестное действие со списком целей.");
  }

  return lines.join(newline);
}

async function submitEditorFormatTarget() {
  const button = document.getElementById("submit-btn");
  const checkbox = document.getElementById("editor-field-format-target");
  const manifest = selectedEditorFormatManifest;
  if (!button || button.disabled || !checkbox || !manifest ||
      checkbox.checked === selectedEditorFormatTargetIncluded) return;
  if (!accessToken) {
    showNotify("Нет активного токена", "error");
    return;
  }

  const action = checkbox.checked ? "add" : "remove";
  const url = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    manifest.configPath.split("/").map(encodeURIComponent).join("/");
  const headers = {
    Authorization: "Bearer " + accessToken,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json"
  };
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  showNotify("Сохранение параметров...", "success");
  let saved = false;

  try {
    let currentFile = await fetchEditorManifestJson(
      url + "?ref=main&_=" + Date.now(),
      headers
    );
    let currentContent = decodeEditorManifestContent(currentFile.content);
    let updatedContent = updateEditorFormatTargets(
      currentContent,
      manifest.discussionNumber,
      manifest.commentId,
      action
    );

    if (updatedContent !== currentContent) {
      let response = await fetch(url, {
        method: "PUT",
        headers,
        body: JSON.stringify({
          message: "Update format targets for " + manifest.configPath.split("/").pop(),
          content: encodeEditorRequest(updatedContent),
          sha: currentFile.sha,
          branch: "main"
        })
      });

      if (response.status === 409) {
        currentFile = await fetchEditorManifestJson(
          url + "?ref=main&_=" + Date.now(),
          headers
        );
        currentContent = decodeEditorManifestContent(currentFile.content);
        updatedContent = updateEditorFormatTargets(
          currentContent,
          manifest.discussionNumber,
          manifest.commentId,
          action
        );
        if (updatedContent !== currentContent) {
          response = await fetch(url, {
            method: "PUT",
            headers,
            body: JSON.stringify({
              message: "Update format targets for " + manifest.configPath.split("/").pop(),
              content: encodeEditorRequest(updatedContent),
              sha: currentFile.sha,
              branch: "main"
            })
          });
        } else {
          response = null;
        }
      }

      if (response && !response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.message || "Не удалось сохранить параметры: HTTP " + response.status);
      }
    }

    saved = true;
    showNotify("Параметры сохранены", "success");
  } catch (error) {
    showNotify(error.message || "Параметры не сохранены", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (saved) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
      updateEditorFormatButton();
      updateEditorSubmitAvailability();
      showEditorTeacherStatus();
    }
  }
}

async function submitEditorFormatFolderCleanup() {
  const button = document.getElementById("submit-btn");
  const checkbox = document.getElementById("editor-field-format-cleanup");
  if (!button || button.disabled || !checkbox?.checked || !accessToken) return;
  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (!teacher) {
    showNotify("Преподаватель не определён", "error");
    return;
  }

  const directoryPath = "_discussions/prepublish";
  const directoryUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    directoryPath + "?ref=main&_=" + Date.now();
  const headers = {
    Authorization: "Bearer " + accessToken,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json"
  };
  const suffix = "-" + teacher + ".md";
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  button.disabled = true;
  showNotify("Очистка папки...", "success");
  let cleaned = false;

  try {
    const entries = await fetchEditorManifestJson(directoryUrl, headers);
    const files = entries.filter(entry =>
      entry.type === "file" &&
      typeof entry.name === "string" &&
      entry.name.endsWith(suffix) &&
      entry.name.toLowerCase().endsWith(".md") &&
      typeof entry.sha === "string" &&
      entry.sha
    );
    const targetCheckbox = document.getElementById("editor-field-format-target");
    const targetChanged = targetCheckbox?.checked !== selectedEditorFormatTargetIncluded;
    const selectedManifest = selectedEditorFormatManifest;
    if (targetChanged && selectedManifest) {
      const configUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        selectedManifest.configPath.split("/").map(encodeURIComponent).join("/");
      let configFile = await fetchEditorManifestJson(configUrl + "?ref=main&_=" + Date.now(), headers);
      let configContent = decodeEditorManifestContent(configFile.content);
      let updatedConfig = updateEditorFormatTargets(configContent, selectedManifest.discussionNumber,
        selectedManifest.commentId, targetCheckbox.checked ? "add" : "remove");
      if (updatedConfig !== configContent) {
        let configResponse = await fetch(configUrl, {
          method: "PUT", headers,
          body: JSON.stringify({
            message: "Update format targets for " + selectedManifest.configPath.split("/").pop(),
            content: encodeEditorRequest(updatedConfig), sha: configFile.sha, branch: "main"
          })
        });
        if (configResponse.status === 409) {
          configFile = await fetchEditorManifestJson(configUrl + "?ref=main&_=" + Date.now(), headers);
          configContent = decodeEditorManifestContent(configFile.content);
          updatedConfig = updateEditorFormatTargets(configContent, selectedManifest.discussionNumber,
            selectedManifest.commentId, targetCheckbox.checked ? "add" : "remove");
          if (updatedConfig !== configContent) {
            configResponse = await fetch(configUrl, {
              method: "PUT", headers,
              body: JSON.stringify({
                message: "Update format targets for " + selectedManifest.configPath.split("/").pop(),
                content: encodeEditorRequest(updatedConfig), sha: configFile.sha, branch: "main"
              })
            });
          }
        }
        if (!configResponse.ok) {
          const errorData = await configResponse.json().catch(() => ({}));
          throw new Error(errorData.message || "Не удалось сохранить параметры цели");
        }
      }
      selectedEditorFormatTargetIncluded = targetCheckbox.checked;
    }

    let deletedCount = 0;
    for (const file of files) {
      const fileUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        directoryPath + "/" + encodeURIComponent(file.name);
      const response = await fetch(fileUrl, {
        method: "DELETE",
        headers,
        body: JSON.stringify({
          message: "Delete prepared discussion " + file.name,
          sha: file.sha,
          branch: "main"
        })
      });
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(
          "Не удалось удалить " + file.name + ": " +
          (errorData.message || "HTTP " + response.status)
        );
      }
      deletedCount++;
    }

    cleaned = true;
    selectedEditorFormatManifest = null;
    removeEditorContentBlock();
    const manifestSelect = document.getElementById("editor-field-format-manifest");
    if (manifestSelect) {
      manifestSelect.value = "";
      manifestSelect.classList.add("is-placeholder");
    }
    const deleteCheckbox = document.getElementById("editor-field-format-delete");
    if (targetCheckbox) {
      targetCheckbox.checked = false;
      targetCheckbox.disabled = true;
    }
    if (deleteCheckbox) {
      deleteCheckbox.checked = false;
      deleteCheckbox.disabled = true;
    }
    checkbox.checked = false;
    showNotify(
      deletedCount ? "Удалено файлов: " + deletedCount : "Файлы для очистки отсутствуют",
      "success"
    );
    await loadEditorFormatManifests();
  } catch (error) {
    showNotify(error.message || "Папка не очищена", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (cleaned) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
      button.disabled = false;
      updateEditorFormatButton();
      showEditorTeacherStatus();
      updateEditorSubmitAvailability();
      showEditorTeacherStatus();
    }
  }
}

async function submitEditorFormatManifestDelete() {
  const button = document.getElementById("submit-btn");
  const manifest = selectedEditorFormatManifest;
  if (!button || button.disabled || !manifest || !manifest.sha) return;
  if (!accessToken) {
    showNotify("Нет активного токена", "error");
    return;
  }

  const url = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    manifest.path.split("/").map(encodeURIComponent).join("/");
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  button.disabled = true;
  showNotify("Удаление файла...", "success");
  let deleted = false;

  try {
    const response = await fetch(url, {
      method: "DELETE",
      headers: {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        message: "Delete prepared discussion " + manifest.path.split("/").pop(),
        sha: manifest.sha,
        branch: "main"
      })
    });
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || "Ошибка GitHub API: HTTP " + response.status);
    }
    deleted = true;
    selectedEditorFormatManifest = null;
    removeEditorContentBlock();
    showNotify("Файл удалён", "success");
    await loadEditorFormatManifests();
    const select = document.getElementById("editor-field-format-manifest");
    if (select) {
      select.value = "";
      select.classList.add("is-placeholder");
    }
    const targetCheckbox = document.getElementById("editor-field-format-target");
    const deleteCheckbox = document.getElementById("editor-field-format-delete");
    if (targetCheckbox) {
      targetCheckbox.checked = false;
      targetCheckbox.disabled = true;
    }
    if (deleteCheckbox) {
      deleteCheckbox.checked = false;
      deleteCheckbox.disabled = true;
    }
  } catch (error) {
    showNotify(error.message || "Файл не удалён", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (deleted) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
      button.disabled = false;
      updateEditorFormatButton();
      showEditorTeacherStatus();
    }
  }
}
