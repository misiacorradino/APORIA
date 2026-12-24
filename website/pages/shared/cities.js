
(() => {

    // ======================================
    // PROVISIONAL CITY STARTING POSITIONS
    // All values can be edited on the website.
    // ======================================

    const CITY_SETTINGS = [
        { name: "Torino", lat: 45.06159, lon: 7.67440 },
        { name: "Paris", lat: 48.8566, lon: 2.3522 },
        { name: "Berlin", lat: 52.5200, lon: 13.4050 },
        { name: "London", lat: 51.5074, lon: -0.1278 },
        { name: "Dublin", lat: 53.3498, lon: -6.2603 },
        { name: "Bilbao", lat: 43.2630, lon: -2.9350 },
        { name: "Oslo", lat: 59.9139, lon: 10.7522 },
        { name: "Porto", lat: 41.1579, lon: -8.6291 },
        { name: "Sofia", lat: 42.6977, lon: 23.3219 },
        { name: "Istanbul", lat: 41.0082, lon: 28.9784 }
    ];

    const EARTH_RADIUS = 6371000;
    const grid = document.getElementById("city-grid");

    let originalPoints = null;
    let detailMap = null;
    let detailLine = null;
    let photoMarkers = [];

    const entries = [];

    // ======================================
    // STYLING FOR NEW CONTROLS
    // ======================================

    const style = document.createElement("style");

    style.textContent = `
        .city-preview {
            cursor: pointer;
        }

        .city-controls {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 6px;
            margin-top: 14px;
        }

        .city-controls label {
            font-size: 10px;
            color: #555;
        }

        .city-controls input {
            width: 100%;
            margin-top: 5px;
            padding: 5px;
            border: 1px solid #ddd;
            font-family: inherit;
            font-size: 11px;
        }

        .story-button {
            margin-top: 14px;
            padding: 10px;
            width: 100%;
            background: #9F6198;
            border: 0;
            color: white;
            cursor: pointer;
            font-family: inherit;
        }

        .story-button:disabled {
            opacity: 0.5;
            cursor: default;
        }

        #city-story {
            margin: 40px 0;
            padding: 26px;
            background: white;
            color: #222;
            border-radius: 12px;
        }

        #city-story[hidden] {
            display: none;
        }

        #story-map {
            width: 100%;
            height: 350px;
            margin: 20px 0;
        }

        #story-text {
            max-width: 760px;
            white-space: pre-wrap;
            line-height: 1.9;
            font-size: 14px;
        }

        #story-gallery {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 18px;
            margin: 30px 0;
        }

        #story-gallery img {
            display: block;
            width: 100%;
            aspect-ratio: 4 / 3;
            object-fit: cover;
        }

        #story-gallery figcaption {
            font-size: 10px;
            line-height: 1.5;
            margin-top: 8px;
        }

        #story-gallery a {
            color: #7d4075;
        }

        .action-button {
            padding: 10px 16px;
            font-family: inherit;
            background: white;
            border: 1px solid #777;
            cursor: pointer;
        }

        @media (max-width: 700px) {
            #story-gallery {
                grid-template-columns: repeat(2, 1fr);
            }
        }
    `;

    document.head.appendChild(style);


    // ======================================
    // GEOMETRICAL WALK TRANSLATION
    // ======================================

    function translateWalk(points, lat, lon, rotation) {

        const first = points[0];
        const rad = Math.PI / 180;
        const deg = 180 / Math.PI;
        const angle = rotation * rad;

        return points.map(point => {

            const east =
                (point.lon - first.lon) *
                rad * EARTH_RADIUS *
                Math.cos(first.lat * rad);

            const north =
                (point.lat - first.lat) *
                rad * EARTH_RADIUS;

            const newEast =
                east * Math.cos(angle) -
                north * Math.sin(angle);

            const newNorth =
                east * Math.sin(angle) +
                north * Math.cos(angle);

            return {
                ...point,
                lat: lat + newNorth / EARTH_RADIUS * deg,
                lon: lon + newEast /
                    (
                        EARTH_RADIUS *
                        Math.cos(lat * rad)
                    ) * deg
            };
        });
    }


    // ======================================
    // CREATE STORY VIEW
    // ======================================

    const panel = document.createElement("section");
    panel.id = "city-story";
    panel.hidden = true;

    panel.innerHTML = `
        <button class="action-button" id="close-story">
            Close story
        </button>

        <h2 id="story-title"></h2>

        <p id="story-status"></p>

        <div id="story-map"></div>

        <div id="story-text"></div>

        <h2>Geographical images</h2>

        <p>
            Existing geotagged images near the
            simulated route. These are not
            photographs taken during the walk.
        </p>

        <div id="story-gallery"></div>

        <p id="story-sources"></p>
    `;

    document.getElementById("route-view").before(panel);

    document.getElementById(
        "close-story"
    ).addEventListener("click", () => {
        panel.hidden = true;
    });


    // ======================================
    // CREATE INPUT CONTROLS FOR TEN CITIES
    // ======================================

    CITY_SETTINGS.forEach((settings, index) => {

        const card = grid.children[index];
        const preview = card.querySelector(".city-preview");
        const info = card.querySelector(".city-info");

        const controls = document.createElement("div");
        controls.className = "city-controls";

        function numberField(label, value) {
            const wrapper = document.createElement("label");
            wrapper.textContent = label;

            const input = document.createElement("input");
            input.type = "number";
            input.step = "any";
            input.value = value;

            wrapper.appendChild(input);
            controls.appendChild(wrapper);

            return input;
        }

        const latInput = numberField(
            "Latitude", settings.lat
        );

        const lonInput = numberField(
            "Longitude", settings.lon
        );

        const rotationInput = numberField(
            "Rotation", 0
        );

        const button = document.createElement("button");
        button.className = "story-button";
        button.textContent = "Generate / Open story";

        const entry = {
            settings,
            card,
            preview,
            latInput,
            lonInput,
            rotationInput,
            button,
            map: null,
            line: null,
            visible: false,
            translated: null,
            story: null,
            busy: false
        };

        info.append(controls, button);
        entries.push(entry);

        function update() {
            if (!originalPoints) return;

            const lat = Number(latInput.value);
            const lon = Number(lonInput.value);
            const rotation = Number(rotationInput.value);

            if (
                !Number.isFinite(lat) ||
                !Number.isFinite(lon) ||
                !Number.isFinite(rotation) ||
                Math.abs(lat) > 90 ||
                Math.abs(lon) > 180
            ) {
                preview.textContent = "Invalid coordinates";
                return;
            }

            entry.translated = translateWalk(
                originalPoints, lat, lon, rotation
            );

            entry.story = null;

            card.querySelector(
                ".city-info p"
            ).textContent = "Translated route ready";

            showPreview(entry);
        }

        entry.update = update;

        [latInput, lonInput, rotationInput].forEach(
            input => input.addEventListener("change", update)
        );

        button.addEventListener("click", () => {
            openStory(entry);
        });

        preview.addEventListener("click", () => {
            openStory(entry);
        });
    });


    // ======================================
    // LAZY-LOAD MAPS WHEN VISIBLE
    // ======================================

    const observer = new IntersectionObserver(
        changes => {
            changes.forEach(change => {
                if (!change.isIntersecting) return;

                const entry = entries.find(
                    e => e.preview === change.target
                );

                if (entry) {
                    entry.visible = true;
                    showPreview(entry);
                }
            });
        },
        { rootMargin: "100px" }
    );

    entries.forEach(entry => {
        observer.observe(entry.preview);
    });


    function showPreview(entry) {

        if (!entry.visible || !entry.translated) {
            return;
        }

        const coords = entry.translated.map(
            p => [p.lat, p.lon]
        );

        if (!entry.map) {

            entry.preview.textContent = "";

            entry.map = L.map(entry.preview, {
                zoomControl: false,
                dragging: false,
                scrollWheelZoom: false,
                doubleClickZoom: false
            });

            L.tileLayer(
                "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                {
                    attribution:
                        "&copy; OpenStreetMap contributors",
                    maxZoom: 19
                }
            ).addTo(entry.map);
        }

        if (entry.line) {
            entry.map.removeLayer(entry.line);
        }

        entry.line = L.polyline(coords, {
            color: "#b94f42",
            weight: 3
        }).addTo(entry.map);

        entry.map.invalidateSize();

        entry.map.fitBounds(
            entry.line.getBounds(),
            { padding: [12, 12] }
        );
    }


    // ======================================
    // DISPLAY INDIVIDUAL STORY
    // ======================================

    function displayStory(entry) {

        if (!entry.story) return;

        document.getElementById(
            "story-text"
        ).textContent = entry.story.story;

        document.getElementById(
            "story-status"
        ).textContent =
            `Qwen narration · ${entry.story.tokens.length} ` +
            "recorded output token IDs";

        const gallery = document.getElementById(
            "story-gallery"
        );

        gallery.replaceChildren();

        const images = entry.story.images || [];

        if (!images.length) {
            const notice = document.createElement("p");
            notice.textContent =
                "No geolocated images were found " +
                "near this simulated route.";
            gallery.appendChild(notice);
        }

        images.forEach(image => {

            const figure = document.createElement("figure");

            const link = document.createElement("a");
            link.href = image.page_url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";

            const img = document.createElement("img");
            img.src = image.url;
            img.alt = image.title;
            img.loading = "lazy";

            link.appendChild(img);

            const caption = document.createElement(
                "figcaption"
            );

            caption.textContent =
                `${image.title} · ` +
                `${image.artist || "Author not supplied"} · ` +
                `${image.license || "Check source licence"}`;

            figure.append(link, caption);
            gallery.appendChild(figure);
        });

        const featureNames = (
            entry.story.features || []
        ).map(feature => feature.name);

        document.getElementById(
            "story-sources"
        ).textContent =
            featureNames.length
                ? "Nearby mapped features: " +
                featureNames.join(", ")
                : "No named map features were verified.";

        // Place available image locations on map.
        photoMarkers.forEach(marker => {
            detailMap.removeLayer(marker);
        });

        photoMarkers = [];

        images.forEach(image => {

            if (
                image.lat == null ||
                image.lon == null
            ) return;

            const marker = L.marker([
                image.lat,
                image.lon
            ]).addTo(detailMap);

            marker.bindPopup(
                document.createTextNode(image.title)
            );

            photoMarkers.push(marker);
        });
    }


    function showDetailMap(entry) {

        const coords = entry.translated.map(
            p => [p.lat, p.lon]
        );

        if (!detailMap) {

            detailMap = L.map("story-map");

            L.tileLayer(
                "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                {
                    maxZoom: 19,
                    attribution:
                        "&copy; OpenStreetMap contributors"
                }
            ).addTo(detailMap);
        }

        if (detailLine) {
            detailMap.removeLayer(detailLine);
        }

        detailLine = L.polyline(coords, {
            color: "#b94f42",
            weight: 4
        }).addTo(detailMap);

        detailMap.invalidateSize();

        detailMap.fitBounds(
            detailLine.getBounds(),
            { padding: [25, 25] }
        );
    }


    async function generateStory(entry, showPanel = true) {

        if (!originalPoints || !entry.translated) {
            alert("Upload a GPX walk first.");
            return;
        }

        if (entry.busy) return;

        if (showPanel) {
            panel.hidden = false;

            document.getElementById(
                "story-title"
            ).textContent = entry.settings.name;

            document.getElementById(
                "story-text"
            ).textContent = "";

            document.getElementById(
                "story-gallery"
            ).replaceChildren();

            showDetailMap(entry);

            panel.scrollIntoView({
                behavior: "smooth"
            });
        }

        if (entry.story) {
            if (showPanel) displayStory(entry);
            return;
        }

        entry.busy = true;
        entry.button.disabled = true;

        entry.card.querySelector(
            ".city-info p"
        ).textContent = "Generating story...";

        if (showPanel) {
            document.getElementById(
                "story-status"
            ).textContent =
                "Retrieving geography, images and " +
                "generating narration locally...";
        }

        try {

            const response = await fetch(
                "/api/city-story",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        city: entry.settings.name,
                        points: entry.translated
                    })
                }
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.detail || "Generation failed."
                );
            }

            entry.story = data;

            entry.card.querySelector(
                ".city-info p"
            ).textContent = "Story generated";

            if (showPanel) {
                displayStory(entry);
            }

        } catch (error) {

            entry.card.querySelector(
                ".city-info p"
            ).textContent =
                "Error: " + error.message;

            if (showPanel) {
                document.getElementById(
                    "story-status"
                ).textContent =
                    "Error: " + error.message;
            }

        } finally {
            entry.busy = false;
            entry.button.disabled = false;
        }
    }


    function openStory(entry) {

        if (!entry.translated) {
            alert("Upload a GPX walk first.");
            return;
        }

        generateStory(entry, true);
    }


    // ======================================
    // GENERATE ALL TEN STORIES
    // ======================================

    const allButton = document.createElement("button");
    allButton.className = "action-button";
    allButton.textContent = "Generate all ten stories";
    allButton.style.marginBottom = "24px";

    grid.before(allButton);

    allButton.addEventListener("click", async () => {

        if (!originalPoints) {
            alert("Upload your walk first.");
            return;
        }

        allButton.disabled = true;

        try {
            for (let i = 0; i < entries.length; i++) {

                allButton.textContent =
                    `Generating ${i + 1} / 10: ` +
                    entries[i].settings.name;

                await generateStory(entries[i], false);
            }
        } finally {
            allButton.disabled = false;
            allButton.textContent =
                "Generate all ten stories";
        }
    });


    // ======================================
    // RECEIVE THE UPLOADED GPX DATA
    // ======================================

    window.addEventListener("walk:ready", event => {

        originalPoints = event.detail.points;

        entries.forEach(entry => {
            entry.update();
        });

        allButton.disabled = false;

        console.log(
            "Preparing ten translated walks:",
            originalPoints.length,
            "GPS observations"
        );
    });

})();
