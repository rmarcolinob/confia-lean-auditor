const form = document.querySelector("#login-form");
const error = document.querySelector("#login-error");
form.addEventListener("submit", async event => {
  event.preventDefault();
  error.textContent = "";
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const response = await fetch("/auth/login", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ login: document.querySelector("#login").value.trim(),
        password: document.querySelector("#password").value }),
    });
    document.querySelector("#password").value = "";
    if (!response.ok) { error.textContent = "Credenciais inválidas."; return; }
    const user = await response.json();
    const destination = {
      STUDENT: "/#student/home",
      TEACHER: "/tme?view=home",
      SCHOOL_MANAGER: "/#management/home",
      NETWORK_MANAGER: "/#management/home",
    }[user.role];
    location.replace(destination || "/");
    // Hash-only destinations need to load the authenticated shell at /.
    // The correction dashboard has its own document; let replace navigate to it.
    if (!destination || destination.startsWith("/#")) location.reload();
  } catch (_exception) {
    document.querySelector("#password").value = "";
    error.textContent = "Não foi possível entrar. Tente novamente.";
  } finally {
    button.disabled = false;
  }
});
