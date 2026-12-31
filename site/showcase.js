(() => {
    "use strict";

    const dialog = document.querySelector("dialog");
    const screenshot = dialog.querySelector("img");
    const pan = dialog.querySelector(".pan");
    const interfaces = document.querySelector(".interfaces");

    function loadSelection() {
        const image = document.querySelector('[role="tabpanel"]:not([hidden]) figure:not([hidden]) img');
        if (image && !image.src) image.src = image.dataset.src;
    }

    function selectInterface() {
        const value = interfaces.querySelector(":checked").value;
        for (const view of document.querySelectorAll("[data-interface]")) {
            view.hidden = view.dataset.interface !== value;
        }
    }
    interfaces.addEventListener("change", () => {
        selectInterface();
        loadSelection();
    });
    selectInterface();

    const tabs = [...document.querySelectorAll('[role="tab"]')];

    function selectView(selected) {
        for (const tab of tabs) {
            const active = tab === selected;
            tab.tabIndex = active ? 0 : -1;
            tab.setAttribute("aria-selected", String(active));
            document.getElementById(tab.getAttribute("aria-controls")).hidden = !active;
        }
        loadSelection();
        selected.focus({ preventScroll: true });
    }

    tabs.forEach((tab, index) => {
        tab.addEventListener("click", () => selectView(tab));
        tab.addEventListener("keydown", event => {
            const next = {
                ArrowLeft: (index + tabs.length - 1) % tabs.length,
                ArrowRight: (index + 1) % tabs.length,
                Home: 0,
                End: tabs.length - 1
            }[event.key];
            if (next === undefined) return;
            event.preventDefault();
            selectView(tabs[next]);
        });
    });

    const showcase = new IntersectionObserver(entries => {
        if (!entries.some(entry => entry.isIntersecting)) return;
        loadSelection();
        showcase.disconnect();
    }, { rootMargin: "350px 0px" });
    showcase.observe(document.querySelector("#workstation"));

    for (const frame of document.querySelectorAll(".frame")) {
        const image = frame.querySelector("img");
        frame.addEventListener("click", () => {
            screenshot.alt = image.alt;
            screenshot.src = image.dataset.src;
            dialog.showModal();
            pan.scrollTo(screenshot.clientWidth * Number(frame.dataset.focus) - pan.clientWidth / 2, 0);
        });
    }
    dialog.addEventListener("close", () => screenshot.removeAttribute("src"));
    dialog.addEventListener("click", event => {
        if (event.target === dialog || event.target.closest("button")) dialog.close();
    });
})();
