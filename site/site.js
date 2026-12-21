(() => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function restart(el, cls) {
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
  }

  // Tablists: folder tabs on the hero stack, and the steps of the run.
  function tablist(list, onSelect) {
    const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
    const vertical = list.getAttribute("aria-orientation") === "vertical";
    function select(tab, focus) {
      tabs.forEach((t) => {
        const on = t === tab;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
        const panel = document.getElementById(t.getAttribute("aria-controls"));
        if (panel) panel.hidden = !on;
      });
      if (focus) tab.focus();
      if (onSelect) onSelect(tab, tabs.indexOf(tab));
    }
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => select(tab, false));
      tab.addEventListener("keydown", (e) => {
        const nextKeys = vertical ? ["ArrowDown", "ArrowRight"] : ["ArrowRight"];
        const prevKeys = vertical ? ["ArrowUp", "ArrowLeft"] : ["ArrowLeft"];
        let next = null;
        if (nextKeys.includes(e.key)) next = tabs[(i + 1) % tabs.length];
        else if (prevKeys.includes(e.key)) next = tabs[(i - 1 + tabs.length) % tabs.length];
        else if (e.key === "Home") next = tabs[0];
        else if (e.key === "End") next = tabs[tabs.length - 1];
        if (next) { e.preventDefault(); select(next, true); }
      });
    });
    return { select, tabs };
  }

  // Hero: each task's table becomes a sheet showing one row at a time.
  const stack = document.querySelector("[data-stack]");
  if (stack) {
    const tasks = Array.from(stack.querySelectorAll("[data-task]"));
    const state = new Map();
    let current = tasks[0];

    function field(label, valueNode, extraClass) {
      const div = document.createElement("div");
      div.className = "field" + (extraClass ? " " + extraClass : "");
      const span = document.createElement("span");
      span.className = "field-label";
      span.textContent = label;
      div.append(span, valueNode);
      return div;
    }

    function build(task) {
      const heads = Array.from(task.querySelectorAll("thead th"));
      const rows = Array.from(task.querySelectorAll("tbody tr")).map((tr) =>
        Array.from(tr.children).map((td) => td.textContent.trim()));
      heads.forEach((th, col) => {
        if (th.dataset.kind !== "choice") return;
        const tones = Object.fromEntries(th.dataset.options.split(" ").map((p) => p.split(":")));
        task.querySelectorAll(`tbody tr > :nth-child(${col + 1})`).forEach((td) => {
          const mark = document.createElement("span");
          mark.className = "mark " + tones[td.textContent.trim()];
          mark.textContent = td.textContent.trim();
          td.replaceChildren(mark);
        });
      });
      const record = document.createElement("div");
      record.className = "record";
      record.setAttribute("aria-live", "polite");
      task.querySelector(".table-scroll").before(record);
      state.set(task, { heads, rows, record, index: 0 });
      render(task, false);
    }

    function render(task, animate) {
      const s = state.get(task);
      const row = s.rows[s.index];
      s.record.replaceChildren();
      const inputs = document.createElement("div");
      const answers = document.createElement("div");
      answers.className = "answers";
      s.heads.forEach((th, col) => {
        const kind = th.dataset.kind;
        const label = th.textContent.trim();
        const text = row[col];
        if (kind === "id") return;
        if (kind === "choice") {
          const opts = document.createElement("div");
          opts.className = "options";
          th.dataset.options.split(" ").forEach((pair) => {
            const [name, tone] = pair.split(":");
            const box = document.createElement("span");
            box.className = "option";
            box.textContent = name;
            if (name === text) {
              box.classList.add("is-chosen", tone);
              box.setAttribute("aria-label", name + " (chosen)");
            }
            opts.append(box);
          });
          answers.append(field(label, opts));
          return;
        }
        const value = document.createElement("p");
        value.className = "value";
        if (kind === "input") {
          value.textContent = text;
          inputs.append(field(label, value, th.classList.contains("path") ? "field-path" : ""));
        } else {
          const fill = document.createElement("span");
          fill.className = "fill";
          fill.textContent = text;
          value.append(fill);
          answers.append(field(label, value));
        }
      });
      s.record.append(inputs, answers);
      task.querySelector("[data-pos]").textContent = `Record ${s.index + 1} of ${s.rows.length}`;
      if (animate && !reduceMotion) restart(s.record, "is-filling");
    }

    tasks.forEach(build);
    document.documentElement.classList.add("js");

    tablist(stack.querySelector(".folder-tabs"), (tab) => {
      current = document.getElementById(tab.getAttribute("aria-controls"));
      render(current, true);
    });

    const controls = stack.querySelector("[data-stack-controls]");
    controls.hidden = false;
    controls.querySelectorAll("[data-step]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = state.get(current);
        s.index = (s.index + Number(btn.dataset.step) + s.rows.length) % s.rows.length;
        render(current, true);
      });
    });
    const viewBtn = controls.querySelector("[data-view-toggle]");
    viewBtn.addEventListener("click", () => {
      const table = !stack.classList.contains("is-table");
      stack.classList.toggle("is-table", table);
      viewBtn.setAttribute("aria-pressed", String(table));
      viewBtn.textContent = table ? "Show one row at a time" : "Show all rows as a table";
      controls.querySelectorAll("[data-step]").forEach((b) => { b.disabled = table; });
    });
  }

  // The run: one set of steps, shown as a conversation or as commands.
  const run = document.querySelector(".run");
  if (run) {
    const routeBtns = Array.from(run.querySelectorAll("[data-route-btn]"));
    routeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        run.dataset.route = btn.dataset.routeBtn;
        routeBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
        const open = run.querySelector('.step-panel:not([hidden])');
        if (open && open.id === "sp4") play(open);
      });
    });

    run.querySelectorAll(".ledger tr.now .option").forEach((box, i) =>
      box.style.setProperty("--i", String(Math.floor(i / 2))));
    const count = run.querySelector("[data-bar-count]");
    let timer = null;

    function play(panel) {
      if (reduceMotion) return;
      restart(panel, "is-running");
      if (count && run.dataset.route === "cli") {
        clearInterval(timer);
        let n = 0;
        count.textContent = "0";
        timer = setInterval(() => {
          n += 1;
          count.textContent = String(n);
          if (n >= 12) clearInterval(timer);
        }, 2200 / 12);
      }
    }

    tablist(run.querySelector(".steps"), (tab) => {
      const panel = document.getElementById(tab.getAttribute("aria-controls"));
      if (panel.id === "sp4") play(panel);
    });
  }

  // Copy buttons.
  const status = document.getElementById("copy-status");
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.copy);
      if (!target) return;
      const text = target.textContent.trim();
      let ok = false;
      try {
        await navigator.clipboard.writeText(text);
        ok = true;
      } catch {
        const range = document.createRange();
        range.selectNodeContents(target);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      }
      const label = btn.textContent;
      btn.textContent = ok ? "Copied" : "Selected: press Ctrl+C";
      if (status) status.textContent = ok ? "Copied to the clipboard." : "Text selected; copy it with your keyboard.";
      setTimeout(() => { btn.textContent = label; }, 1800);
    });
  });
})();
