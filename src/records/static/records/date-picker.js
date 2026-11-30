const locale = "pt-BR";
const dateLabel = new Intl.DateTimeFormat(locale, { dateStyle: "full", timeZone: "UTC" });
const monthLabel = new Intl.DateTimeFormat(locale, {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});
function calendarDate(year, month, day) {
  const date = new Date(0);
  date.setUTCFullYear(year, month, day);
  return date;
}

function parseDate(value) {
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value.trim());
  const local = /^(\d{1,2})\/(\d{1,2})\/(\d{2}|\d{4})$/.exec(value.trim());
  if (!iso && !local) return null;

  const [, yearPart, monthPart, dayPart] = iso || [null, local[3], local[2], local[1]];
  let year = Number(yearPart);
  if (yearPart.length === 2) year += year < 69 ? 2000 : 1900;
  const month = Number(monthPart) - 1;
  const day = Number(dayPart);
  const date = calendarDate(year, month, day);
  return year > 0 && date.getUTCFullYear() === year &&
    date.getUTCMonth() === month && date.getUTCDate() === day ? date : null;
}

function formatDate(date) {
  const day = String(date.getUTCDate()).padStart(2, "0");
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const year = String(date.getUTCFullYear()).padStart(4, "0");
  return `${day}/${month}/${year}`;
}

function setupCalendar(dialog) {
  const title = dialog.querySelector("h2");
  const monthHeading = dialog.querySelector("#date-picker-month");
  const grid = dialog.querySelector("tbody");
  let field;
  let trigger;
  let selectedDate;
  let focusedDate;
  let today;

  function drawMonth() {
    const year = focusedDate.getUTCFullYear();
    const month = focusedDate.getUTCMonth();
    const offset = calendarDate(year, month, 1).getUTCDay();
    const total = calendarDate(year, month + 1, 0).getUTCDate();
    const heading = monthLabel.format(focusedDate);
    if (monthHeading.textContent !== heading) monthHeading.textContent = heading;

    grid.replaceChildren();
    for (let start = 1 - offset; start <= total; start += 7) {
      const row = grid.insertRow();
      for (let day = start; day < start + 7; day++) {
        const cell = row.insertCell();
        if (day < 1 || day > total) continue;

        const date = calendarDate(year, month, day);
        const button = document.createElement("button");
        button.type = "button";
        button.className = "date-picker-day";
        button.dataset.day = day;
        button.textContent = day;
        button.tabIndex = day === focusedDate.getUTCDate() ? 0 : -1;
        button.setAttribute("aria-label", dateLabel.format(date));
        if (date.getTime() === today.getTime()) button.setAttribute("aria-current", "date");
        cell.setAttribute("aria-selected", String(date.getTime() === selectedDate?.getTime()));
        cell.append(button);
      }
    }
  }

  function focusDay() {
    grid.querySelector('[tabindex="0"]').focus();
  }

  function moveTo(date, focus) {
    if (date.getUTCFullYear() < 1 || date.getUTCFullYear() > 9999) return;
    focusedDate = date;
    drawMonth();
    if (focus) focusDay();
  }

  function moveMonth(amount, focus) {
    const year = focusedDate.getUTCFullYear();
    const month = focusedDate.getUTCMonth() + amount;
    const lastDay = calendarDate(year, month + 1, 0).getUTCDate();
    moveTo(calendarDate(year, month, Math.min(focusedDate.getUTCDate(), lastDay)), focus);
  }

  function chooseDate(date) {
    field.value = formatDate(date);
    dialog.close();
  }

  for (const button of dialog.querySelectorAll("[data-month-step]")) {
    button.addEventListener("click", () => moveMonth(Number(button.dataset.monthStep), false));
  }
  dialog.querySelector("[data-choose-today]").addEventListener("click", () => chooseDate(today));
  dialog.addEventListener("close", () => trigger.focus());

  grid.addEventListener("click", (event) => {
    const day = Number(event.target.dataset.day);
    if (!day) return;
    chooseDate(calendarDate(focusedDate.getUTCFullYear(), focusedDate.getUTCMonth(), day));
  });

  grid.addEventListener("keydown", (event) => {
    const directions = {
      ArrowLeft: -1,
      ArrowRight: 1,
      ArrowUp: -7,
      ArrowDown: 7,
      Home: -focusedDate.getUTCDay(),
      End: 6 - focusedDate.getUTCDay(),
    };
    if (Object.hasOwn(directions, event.key)) {
      event.preventDefault();
      moveTo(calendarDate(
        focusedDate.getUTCFullYear(),
        focusedDate.getUTCMonth(),
        focusedDate.getUTCDate() + directions[event.key],
      ), true);
    } else if (event.key === "PageUp" || event.key === "PageDown") {
      event.preventDefault();
      const direction = event.key === "PageUp" ? -1 : 1;
      moveMonth(direction * (event.shiftKey ? 12 : 1), true);
    }
  });

  for (const input of document.querySelectorAll('.record-editor input[type="date"]')) {
    const value = input.getAttribute("value") || "";
    const date = parseDate(value);
    const label = input.labels[0].textContent.trim().replace(/:$/, "");
    input.type = "text";
    input.value = date ? formatDate(date) : value;
    input.placeholder = "DD/MM/AAAA";
    const description = input.getAttribute("aria-describedby");
    input.setAttribute(
      "aria-describedby",
      [description, "date-picker-format"].filter(Boolean).join(" "),
    );

    const wrapper = document.createElement("div");
    wrapper.className = "date-picker-field";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm btn-brand-tint";
    button.textContent = "Calendário";
    button.setAttribute("aria-haspopup", "dialog");
    button.setAttribute("aria-label", `Abrir calendário para ${label.toLocaleLowerCase(locale)}`);
    input.before(wrapper);
    wrapper.append(input, button);

    button.addEventListener("click", () => {
      const now = new Date();
      today = calendarDate(now.getFullYear(), now.getMonth(), now.getDate());
      field = input;
      trigger = button;
      selectedDate = parseDate(input.value);
      focusedDate = selectedDate || today;
      title.textContent = label;
      drawMonth();
      dialog.showModal();
      focusDay();
    });
  }
}

const dialog = document.getElementById("record-date-picker");
if (typeof dialog?.showModal === "function") setupCalendar(dialog);
