(() => {
  const menu = document.querySelector(".menu-toggle");
  const navigation = document.querySelector("#navigation");
  const services = document.querySelector(".nav-services");
  document.documentElement.classList.add("js");

  const closeMenu = () => {
    menu.setAttribute("aria-expanded", "false");
    navigation.classList.remove("is-open");
  };

  menu.addEventListener("click", () => {
    const isOpen = menu.getAttribute("aria-expanded") === "true";
    menu.setAttribute("aria-expanded", String(!isOpen));
    navigation.classList.toggle("is-open", !isOpen);
  });

  document.addEventListener("click", (event) => {
    if (!services.contains(event.target)) services.open = false;
    if (!navigation.contains(event.target) && !menu.contains(event.target)) closeMenu();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (services.open) {
      services.open = false;
      services.querySelector("summary").focus();
    } else if (menu.getAttribute("aria-expanded") === "true") {
      closeMenu();
      menu.focus();
    }
  });

  navigation.addEventListener("click", (event) => {
    if (event.target.closest("a")) closeMenu();
  });

  const copyEmail = document.querySelector(".copy-email");
  if (copyEmail) {
    const email = document.querySelector(".contact-email a");
    const status = document.querySelector(".copy-email-status");
    let latestAttempt = 0;
    copyEmail.addEventListener("click", async () => {
      const attempt = ++latestAttempt;
      status.textContent = "";
      try {
        await navigator.clipboard.writeText(email.textContent.trim());
        if (attempt === latestAttempt) status.textContent = "E-Mail-Adresse kopiert.";
      } catch {
        if (attempt === latestAttempt) status.textContent = "Bitte die sichtbare E-Mail-Adresse markieren und manuell kopieren.";
      }
    });
    copyEmail.hidden = false;
  }
})();
