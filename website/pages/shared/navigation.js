(() => {
    const pages = [
        { name: "A walk", url: "/" },
        { name: "Experiment 01", url: "/static/hurricane.html" },
        { name: "Experiment 02", url: "/static/hurricane_02.html" },
        { name: "Physical walk 01", url: "/static/hurricane_walk/index.html" },
        { name: "Training laboratory", url: "/laboratories/training/" },
        { name: "Photographic laboratory", url: "/laboratories/photographic/" },
        { name: "Live V2 — Linguistic", url: "/static/hurricane_live.html" },
        { name: "Live V3 — Photographic", url: "/static/hurricane_live_v3.html" },
        { name: "Live V4 — Spatial dialogue", url: "/static/hurricane_live_v4.html" }
    ];
    const navigation = document.getElementById("navigation");
    if (!navigation) return;
    const normalize = p => p === '/static/index.html' ? '/' : p.replace(/\/$/, '') || '/';
    const currentPage = normalize(window.location.pathname);
    navigation.replaceChildren();
    pages.forEach(page => {
        const link = document.createElement("a");
        link.href = page.url;
        link.textContent = page.name;
        if (currentPage === normalize(page.url)) {
            link.classList.add("active");
            link.setAttribute("aria-current", "page");
        }
        navigation.appendChild(link);
    });
})();
