(() => {
    const page = location.pathname === "/static/index.html"
        ? "/"
        : location.pathname;

    const storageKey = "ai-walk:" + page;

    function save() {
        const fields = {};

        document.querySelectorAll(
            "input[id], textarea[id], select[id]"
        ).forEach(field => {

            if (field.type !== "file") {
                fields[field.id] = field.value;
            }

        });

        localStorage.setItem(
            storageKey,
            JSON.stringify(fields)
        );
    }

    function restore() {
        const fields = JSON.parse(
            localStorage.getItem(storageKey) || "{}"
        );

        Object.entries(fields).forEach(([id, value]) => {

            const field = document.getElementById(id);

            if (field && field.type !== "file") {
                field.value = value;

                field.dispatchEvent(new Event("input"));
                field.dispatchEvent(new Event("change"));
            }

        });
    }

    document.addEventListener("input", save);
    document.addEventListener("change", save);

    window.addEventListener("pagehide", save);

    restore();
})();