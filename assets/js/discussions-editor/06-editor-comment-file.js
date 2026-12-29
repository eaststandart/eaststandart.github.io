/**
 * @module  06-editor-comment-file.js
 * @about   Модуль загрузки и сохранения выбранного Markdown-файла Editor.
 * @purpose Работа с GitHub Contents API, проверка SHA и повторные попытки при временных ошибках.
 * @author  EastLab
 * @version 1.0.0
 */

// ФУНКЦИЯ: waitEditorManifestRetry
// НАЗНАЧЕНИЕ: Ожидает перед повторной попыткой после временной ошибки GitHub API.
function waitEditorManifestRetry(seconds, attempt) {
  return new Promise(resolve => {
    let remaining = seconds;

    showNotify(
      "Ошибка сети. Повтор загрузки " + attempt + "/3 через " + remaining + " сек.",
      "error"
    );

    const timer = setInterval(() => {
      remaining--;

      if (remaining <= 0) {
        clearInterval(timer);
        resolve();
        return;
      }

      showNotify(
        "Ошибка сети. Повтор загрузки " + attempt + "/3 через " + remaining + " сек.",
        "error"
      );
    }, 1000);
  });
}

// ФУНКЦИЯ: fetchEditorManifestJson
// НАЗНАЧЕНИЕ: Получает JSON из GitHub API с повторными попытками при сетевых ошибках и HTTP 5xx.
async function fetchEditorManifestJson(url, headers) {
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const response = await fetch(url, { headers, cache: "no-store" });

      if (!response.ok) {
        const error = new Error("Ошибка GitHub API: HTTP " + response.status);
        error.status = response.status;
        throw error;
      }

      return await response.json();
    } catch (error) {
      const isNetworkError =
        error instanceof TypeError ||
        (error.status >= 500 && error.status <= 599);

      if (!isNetworkError || attempt === 3) throw error;
      await waitEditorManifestRetry(60, attempt + 1);
    }
  }
}

// ФУНКЦИЯ: saveEditorManifestOnce
// НАЗНАЧЕНИЕ: Обновляет выбранный Markdown-файл и разрешает конфликт SHA по схеме Конструктора.
async function saveEditorManifestOnce(manifest, markdown, knownSha) {
  const encodedPath = manifest.path.split("/").map(encodeURIComponent).join("/");
  const url =
    "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    encodedPath;
  const headers = {
    Authorization: "Bearer " + accessToken,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json"
  };

  async function getCurrentFile() {
    const response = await fetch(url + "?ref=main&_=" + Date.now(), {
      method: "GET",
      headers,
      cache: "no-store"
    });

    if (response.status === 404) return null;

    if (!response.ok) {
      const error = new Error("Ошибка проверки файла: HTTP " + response.status);
      error.status = response.status;
      throw error;
    }

    return await response.json();
  }

  async function putFile(sha) {
    const payload = {
      message: "Update prepared discussion " + manifest.path.split("/").pop(),
      content: encodeEditorRequest(markdown),
      branch: "main"
    };

    if (sha) payload.sha = sha;

    return await fetch(url, {
      method: "PUT",
      headers,
      body: JSON.stringify(payload)
    });
  }

  const existingFile = knownSha ? { sha: knownSha } : await getCurrentFile();

  if (
    existingFile?.content &&
    decodeEditorManifestContent(existingFile.content) === markdown
  ) {
    return { result: existingFile, alreadySaved: true };
  }

  let response = await putFile(existingFile?.sha || null);

  if (response.status === 409) {
    const latestFile = await getCurrentFile();

    if (!latestFile) {
      response = await putFile(null);
    } else {
      if (
        latestFile.content &&
        decodeEditorManifestContent(latestFile.content) === markdown
      ) {
        return { result: latestFile, alreadySaved: true };
      }

      response = await putFile(latestFile.sha);
    }
  }

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    const error = new Error(
      errorData.message || "Комментарий не сохранён: HTTP " + response.status
    );
    error.status = response.status;
    throw error;
  }

  return { result: await response.json() };
}

// ФУНКЦИЯ: saveEditorManifestMarkdown
// НАЗНАЧЕНИЕ: Сохраняет выбранный манифест с повторными попытками при временных ошибках.
async function saveEditorManifestMarkdown(manifest, markdown, knownSha = null) {
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      return await saveEditorManifestOnce(
        manifest,
        markdown,
        attempt === 1 ? knownSha : null
      );
    } catch (error) {
      const isNetworkError =
        error instanceof TypeError ||
        (error.status >= 500 && error.status <= 599);

      if (!isNetworkError || attempt === 3) throw error;
      await waitEditorManifestRetry(60, attempt + 1);
    }
  }
}
