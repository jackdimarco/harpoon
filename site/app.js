(() => {
    "use strict";

    const root = document.documentElement;
    const theme = document.querySelector("#theme");

    function setTheme(name) {
        root.classList.add("theme-switching");
        root.dataset.theme = name;
        theme.setAttribute("aria-label", name === "bone" ? "Switch to Obsidian" : "Switch to Bone");
        document.dispatchEvent(new Event("harpoon-theme"));
        void root.offsetHeight;
        root.classList.remove("theme-switching");
    }

    function restoreTheme() {
        try {
            const saved = localStorage.getItem("harpoon-theme");
            if (saved && saved !== root.dataset.theme) setTheme(saved === "bone" ? "bone" : "obsidian");
        } catch {}
    }
    if (root.dataset.theme === "bone") theme.setAttribute("aria-label", "Switch to Obsidian");
    window.addEventListener("pageshow", restoreTheme);

    theme.addEventListener("click", () => {
        setTheme(root.dataset.theme === "bone" ? "obsidian" : "bone");
        try {
            localStorage.setItem("harpoon-theme", root.dataset.theme);
        } catch {}
    });
    document.addEventListener("keydown", event => {
        if (event.code === "KeyM" && event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.repeat && !document.querySelector("dialog[open]")) {
            event.preventDefault();
            theme.click();
        }
    });

    function bindCopy(button, source, status) {
        const initial = status.textContent;
        let timer;
        button.addEventListener("click", async () => {
            clearTimeout(timer);
            try {
                await navigator.clipboard.writeText(source.textContent);
                status.textContent = "Copied";
            } catch {
                const range = new Range();
                range.selectNodeContents(source);
                const selection = getSelection();
                selection.removeAllRanges();
                selection.addRange(range);
                if (document.execCommand?.("copy")) {
                    selection.removeAllRanges();
                    status.textContent = "Copied";
                } else {
                    status.textContent = "Select Copy";
                }
            }
            timer = setTimeout(() => { status.textContent = initial; }, 1800);
        });
    }

    for (const run of document.querySelectorAll(".run")) {
        const button = document.createElement("button");
        button.type = "button";
        button.setAttribute("aria-label", run.dataset.copy || "Copy command");
        button.innerHTML = '<svg aria-hidden="true"><use href="#copy"/></svg><span aria-live="polite">Copy</span>';
        run.append(button);
        bindCopy(button, run.querySelector("code"), button.querySelector("span"));
    }
})();
