/**
 * @module  02-editor-auth.js
 * @about   Модуль авторизации и проверки доступа к Редактору дискуссий.
 * @purpose Обработка токена GitHub, проверка прав доступа и авторизация пользователя перед запуском интерфейса.
 * @author  EastLab
 * @version 1.0.0
 */

// Настройки репозитория и проверка доступа пользователя.
const repo_owner = "eaststandart";
const repo_name = "eastlab-discussions-editor";
const allowedTeachers = ["eaststandart", "eastemitting"];

let accessToken = localStorage.getItem("github_discussions_editor_token");

// Автоматический вход, если ключ уже сохранен в браузере
document.addEventListener("DOMContentLoaded", () => {
  if (typeof initDiscussionsEditor === "function") {
    initDiscussionsEditor();
  }
  const modeSelect = document.getElementById("editor-mode");
  if (modeSelect) modeSelect.disabled = true;

  if (accessToken) {
    showEditor();
  }
});

// ФУНКЦИЯ: submitToken
// НАЗНАЧЕНИЕ: Проверяет введённый токен GitHub и сохраняет его после успешного ответа API.
function submitToken() {
  const tokenValue = document.getElementById("token-input").value.trim();
  if (!tokenValue) {
    alert("Пожалуйста, введите ключ доступа!");
    return;
  }

  const loginButton = document.getElementById("btn-login");
  loginButton.disabled = true;
  loginButton.innerText = "Проверка пароля...";
  const processStartedAt = Date.now();

  fetch("https://api.github.com/user", {
    headers: { "Authorization": `token ${tokenValue}` }
  })
  .then(async response => {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));

    if (response.ok) {
      localStorage.setItem("github_discussions_editor_token", tokenValue);
      accessToken = tokenValue;

      response.json().then(userData => {
        localStorage.setItem("github_discussions_editor_logged_user", userData.login);
        showEditor();
      });
    } else {
      alert("Неверный ключ доступа! Проверьте символы.");
      loginButton.disabled = false;
      loginButton.innerText = "🔓 Подключить редактор";
    }
  })
  .catch(async err => {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    console.error(err);
    alert("Ошибка сети. Проверьте интернет-соединение.");
    loginButton.disabled = false;
    loginButton.innerText = "🔓 Подключить редактор";
  });
}

// ФУНКЦИЯ: showEditor
// НАЗНАЧЕНИЕ: Открывает рабочую область редактора и запускает проверку доступа.
async function showEditor() {
  setEditorFormLock(true);
  const processStartedAt = Date.now();
  showNotify("Загрузка редактора...", "success");

  document.getElementById("auth-section").classList.add("hidden");
  document.getElementById("editor-section").classList.remove("hidden");

  const instructions = document.getElementById("instructions-section");
  if (instructions) instructions.classList.add("hidden");

  const remaining = 2000 - (Date.now() - processStartedAt);
  if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
  checkTeacherAuthorization();
}

// ФУНКЦИЯ: logoutTeacher
// НАЗНАЧЕНИЕ: Завершает сеанс и удаляет сохранённые данные авторизации.
function logoutTeacher() {
  if (confirm("Вы уверены, что хотите выйти из редактора и сменить ключ доступа?")) {
    localStorage.removeItem("github_discussions_editor_token");
    localStorage.removeItem("github_discussions_editor_logged_user");
    accessToken = null;

    window.location.reload();
  }
}

// ФУНКЦИЯ: checkTeacherAuthorization
// НАЗНАЧЕНИЕ: Повторно проверяет токен GitHub и подтверждает право пользователя на доступ.
function checkTeacherAuthorization() {
  showNotify("Идентификация пользователя...", "success");

  // Параллельный замок: таймер не менее 2 секунд и реальный сетевой запрос к GitHub.
  const timerPromise = new Promise(resolve => setTimeout(resolve, 2000));
  const networkPromise = fetch("https://api.github.com/user", {
    headers: { "Authorization": `token ${accessToken}` }
  }).then(response => {
    if (!response.ok) throw new Error("AUTH_FAILED");
    return response.json();
  });

  Promise.all([timerPromise, networkPromise])
  .then(([_, userData]) => {
    const userLogin = userData.login;

    if (!allowedTeachers.includes(userLogin)) {
      showNotify("Доступ заблокирован", "error");
      localStorage.removeItem("github_discussions_editor_token");
      setEditorFormLock(false);
      return;
    }

    localStorage.setItem("github_discussions_editor_logged_user", userLogin);

    showNotify("👨‍🎓 Преподаватель: " + userLogin, "info");
    setEditorFormLock(false);
    if (typeof initDiscussionsEditor === "function") {
      initDiscussionsEditor();
    }
  })
  .catch(err => {
    console.error(err);
    showNotify("Ошибка идентификации", "error");
    setEditorFormLock(false);
  });
}
