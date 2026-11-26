document.documentElement.classList.replace("no-js", "js");

const copyStatus = document.getElementById("copy-status");

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.className = "sr-only";
    document.body.append(area);
    area.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {}
    area.remove();
    return copied;
  }
}

function selectContents(node) {
  const range = document.createRange();
  range.selectNodeContents(node);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
}

for (const button of document.querySelectorAll("[data-copy]")) {
  const label = button.querySelector(".label");
  const idle = label.textContent;
  let timer;

  button.addEventListener("click", async () => {
    const source = document.getElementById(button.dataset.copy);
    const copied = await copyText(source.textContent);
    clearTimeout(timer);
    if (copied) {
      label.textContent = button.dataset.done;
      button.classList.add("is-copied");
      copyStatus.textContent = "Copied to the clipboard.";
    } else {
      selectContents(source);
      label.textContent = "Selected";
      copyStatus.textContent = "Copy failed. The text is selected so you can copy it yourself.";
    }
    timer = setTimeout(() => {
      label.textContent = idle;
      button.classList.remove("is-copied");
      copyStatus.textContent = "";
    }, 2000);
  });
}

const tabs = [...document.querySelectorAll('[role="tab"]')];

function selectTab(tab) {
  for (const other of tabs) {
    const selected = other === tab;
    other.setAttribute("aria-selected", String(selected));
    other.tabIndex = selected ? 0 : -1;
    document.getElementById(other.getAttribute("aria-controls")).hidden = !selected;
  }
}

for (const tab of tabs) {
  tab.addEventListener("click", () => selectTab(tab));
  tab.addEventListener("keydown", (event) => {
    const index = tabs.indexOf(tab);
    const next = {
      ArrowRight: tabs[(index + 1) % tabs.length],
      ArrowLeft: tabs[(index - 1 + tabs.length) % tabs.length],
      Home: tabs[0],
      End: tabs[tabs.length - 1],
    }[event.key];
    if (!next) return;
    event.preventDefault();
    selectTab(next);
    next.focus();
  });
}

const initial = tabs.find((tab) => tab.getAttribute("aria-selected") === "true");
if (initial) selectTab(initial);
