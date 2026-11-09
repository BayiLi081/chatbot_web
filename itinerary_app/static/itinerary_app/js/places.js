(() => {
    const root = document.querySelector('.places-panel');
    const dialog = document.querySelector('.places-dialog');
    const form = dialog.querySelector('.places-form');
    const status = root.querySelector('.places-status');
    const list = root.querySelector('.places-list');
    const empty = root.querySelector('.places-empty');
    const results = root.querySelector('.places-results');
    const error = form.querySelector('.places-form-error');
    const deleteButton = form.querySelector('.places-delete');
    const saveButton = form.querySelector('.places-save');
    const csrf = form.elements.csrfmiddlewaretoken.value;
    const api = new URL('places/', window.location.href);
    let map;
    let markers;
    let currentId = null;
    let savedPlaces = [];
    let loaded = false;

    async function request(url, options = {}) {
        const response = await fetch(url, options);
        const data = await response.json().catch(() => null);
        if (!response.ok) {
            throw new Error(data?.error || `Request failed (${response.status}). Please try again.`);
        }
        if (!data) throw new Error('The server returned an invalid response.');
        return data;
    }

    function openEditor(place = {}) {
        if (!loaded) {
            status.textContent = 'Saved places are not available yet. Reload the page to try again.';
            return;
        }
        currentId = place.id ?? null;
        form.reset();
        for (const field of ['name', 'latitude', 'longitude', 'visited_on', 'activities', 'impression']) {
            form.elements[field].value = place[field] ?? '';
        }
        form.querySelector('h2').textContent = currentId === null ? 'Add place' : 'Edit place';
        deleteButton.hidden = currentId === null;
        error.textContent = '';
        dialog.showModal();
        form.elements.name.focus();
    }

    function render() {
        list.replaceChildren();
        empty.hidden = savedPlaces.length > 0;
        if (markers) markers.clearLayers();
        for (const place of savedPlaces) {
            const item = document.createElement('li');
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'button--secondary places-item';
            const title = document.createElement('strong');
            title.textContent = place.name;
            const detail = document.createElement('span');
            detail.textContent = place.visited_on ? `Visited ${place.visited_on}` : 'Visit date not set';
            button.append(title, detail);
            button.addEventListener('click', () => openEditor(place));
            item.append(button);
            list.append(item);
            if (markers) {
                const marker = L.marker([Number(place.latitude), Number(place.longitude)], {
                    title: place.name, alt: place.name,
                });
                marker.on('click', () => openEditor(place));
                markers.addLayer(marker);
            }
        }
    }

    async function loadPlaces() {
        const data = await request(api);
        savedPlaces = data.places;
        render();
    }

    if (typeof L === 'undefined') {
        status.textContent = 'The map could not be loaded. You can still add places using coordinates.';
    } else {
        map = L.map('places-map', { worldCopyJump: true }).setView([20, 0], 2);
        markers = L.layerGroup().addTo(map);
        const tiles = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
            maxZoom: 19,
            attribution: 'Tiles &copy; Esri &mdash; Sources: Esri, HERE, Garmin, USGS, Intermap, INCREMENT P, NRCan, Esri Japan, METI, Esri China (Hong Kong), Esri Korea, Esri (Thailand), NGCC, &copy; OpenStreetMap contributors, and the GIS User Community',
        });
        tiles.on('tileerror', () => {
            status.textContent = 'Some map tiles could not be loaded. Check your connection.';
        });
        tiles.addTo(map);
        map.on('click', event => {
            const point = event.latlng.wrap();
            openEditor({ latitude: point.lat.toFixed(6), longitude: point.lng.toFixed(6) });
        });
    }

    root.querySelector('.places-add').addEventListener('click', () => openEditor());
    form.querySelector('.places-cancel').addEventListener('click', () => dialog.close());
    form.addEventListener('submit', async event => {
        event.preventDefault();
        error.textContent = '';
        saveButton.disabled = true;
        const data = Object.fromEntries(new FormData(form));
        delete data.csrfmiddlewaretoken;
        try {
            const url = currentId === null ? api : new URL(`${currentId}/`, api);
            const place = await request(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
                body: JSON.stringify(data),
            });
            if (currentId === null) savedPlaces.unshift(place);
            else savedPlaces = savedPlaces.map(item => item.id === currentId ? place : item);
            render();
            dialog.close();
        } catch (err) {
            error.textContent = err.message;
        } finally {
            saveButton.disabled = false;
        }
    });
    deleteButton.addEventListener('click', async () => {
        if (!window.confirm('Delete this saved place?')) return;
        error.textContent = '';
        deleteButton.disabled = true;
        try {
            await request(new URL(`${currentId}/`, api), {
                method: 'DELETE', headers: { 'X-CSRFToken': csrf },
            });
            savedPlaces = savedPlaces.filter(item => item.id !== currentId);
            render();
            dialog.close();
        } catch (err) {
            error.textContent = err.message;
        } finally {
            deleteButton.disabled = false;
        }
    });

    root.querySelector('.places-search').addEventListener('submit', async event => {
        event.preventDefault();
        results.replaceChildren();
        if (!map) {
            status.textContent = 'The map is unavailable. You can still add places using coordinates.';
            return;
        }
        const query = root.querySelector('#places-query').value.trim();
        if (!query) return;
        const url = new URL('https://nominatim.openstreetmap.org/search');
        url.search = new URLSearchParams({ q: query, format: 'json', limit: '5' });
        try {
            const matches = await request(url);
            if (!matches.length) {
                status.textContent = 'No locations found.';
                return;
            }
            status.textContent = 'Choose a location, then click the map to add a pin.';
            for (const match of matches) {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'button--secondary places-result';
                button.textContent = match.display_name;
                button.addEventListener('click', () => {
                    map.setView([Number(match.lat), Number(match.lon)], 14);
                    results.replaceChildren();
                });
                results.append(button);
            }
        } catch (err) {
            status.textContent = `Location search failed: ${err.message}`;
        }
    });

    loadPlaces().then(() => {
        loaded = true;
        root.querySelector('.places-add').disabled = false;
        if (status.textContent === 'Saved places are not available yet. Reload the page to try again.') {
            status.textContent = '';
        }
    }).catch(err => {
        empty.hidden = true;
        status.textContent = `Saved places could not be loaded: ${err.message}`;
    });
})();
