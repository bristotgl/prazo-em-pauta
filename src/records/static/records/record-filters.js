for (const form of document.querySelectorAll("form[data-submit-on-select]")) {
  // form.elements also includes controls associated from outside the form.
  for (const control of form.elements) {
    if (!(control instanceof HTMLSelectElement)) continue;

    const description = control.getAttribute("aria-describedby");
    control.setAttribute(
      "aria-describedby",
      [description, "select-update-hint"].filter(Boolean).join(" "),
    );
    control.addEventListener("change", () => {
      const destination = new URL(form.action);
      destination.hash = control.id;
      form.action = destination.href;
      form.requestSubmit();
    });

    if (location.hash === `#${control.id}`) {
      const section = control.closest("details");
      if (section) section.open = true;
      control.focus();
      history.replaceState(history.state, "", location.pathname + location.search);
    }
  }
}
