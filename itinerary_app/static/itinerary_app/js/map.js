(function () {
    'use strict';

    const BASEMAP = {
        url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
        options: {
            attribution: 'Tiles &copy; Esri &mdash; Sources: Esri, HERE, Garmin, USGS, Intermap, INCREMENT P, NRCan, Esri Japan, METI, Esri China (Hong Kong), Esri Korea, Esri (Thailand), NGCC, &copy; OpenStreetMap contributors, and the GIS User Community',
            maxZoom: 19,
            referrerPolicy: 'strict-origin-when-cross-origin'
        }
    };

    const DEFAULT_VIEW = {
        center: [1.3521, 103.8198],
        zoom: 4
    };

    const TASK_STYLE = {
        spot: {
            label: 'Tourist Spot',
            markerClass: 'map-marker--spot',
            svgIcon: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path><circle cx="12" cy="13" r="4"></circle></svg>'
        },
        fb: {
            label: 'Food & Beverage',
            markerClass: 'map-marker--food',
            svgIcon: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8h1a4 4 0 0 1 0 8h-1"></path><path d="M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8z"></path><line x1="6" y1="1" x2="6" y2="4"></line><line x1="10" y1="1" x2="10" y2="4"></line><line x1="14" y1="1" x2="14" y2="4"></line></svg>'
        },
        transport: {
            label: 'Transport',
            markerClass: 'map-marker--transport',
            svgIcon: '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="3 11 22 2 13 21 11 13 3 11"></polygon></svg>'
        },
        accommodation: {
            label: 'Accommodation',
            markerClass: 'map-marker--accommodation',
            svgIcon: '<svg t="1776918559973" class="icon" viewBox="0 0 1024 1024" version="1.1" xmlns="http://www.w3.org/2000/svg" p-id="2207" width="200" height="200"><path d="M160.746667 469.333333A85.333333 85.333333 0 0 1 234.666667 341.333333h213.333333a85.12 85.12 0 0 1 64 28.885334A85.12 85.12 0 0 1 576 341.333333h213.333333a85.333333 85.333333 0 0 1 73.92 128H938.666667V256a64 64 0 0 0-64-64H149.333333a64 64 0 0 0-64 64v213.333333h75.413334zM64 512a21.333333 21.333333 0 0 0-21.333333 21.333333v106.666667h938.666666v-106.666667a21.333333 21.333333 0 0 0-21.333333-21.333333H64z m960 256a21.333333 21.333333 0 0 1-21.333333 21.333333h-64v64a21.333333 21.333333 0 0 1-21.333334 21.333334h-128a21.333333 21.333333 0 0 1-21.333333-21.333334v-64H256v64a21.333333 21.333333 0 0 1-21.333333 21.333334H106.666667a21.333333 21.333333 0 0 1-21.333334-21.333334v-64H21.333333a21.333333 21.333333 0 0 1-21.333333-21.333333V533.333333c0-27.861333 17.813333-51.562667 42.666667-60.373333V256a106.666667 106.666667 0 0 1 106.666666-106.666667h725.333334a106.666667 106.666667 0 0 1 106.666666 106.666667v216.96c24.853333 8.810667 42.666667 32.512 42.666667 60.373333v234.666667z m-42.666667-85.333333H42.666667v64h938.666666v-64z m-170.666666 106.666666v42.666667h85.333333v-42.666667h-85.333333zM128 789.333333v42.666667h85.333333v-42.666667H128z m661.333333-405.333333H576a42.666667 42.666667 0 1 0 0 85.333333h213.333333a42.666667 42.666667 0 1 0 0-85.333333z m-341.333333 0H234.666667a42.666667 42.666667 0 1 0 0 85.333333h213.333333a42.666667 42.666667 0 1 0 0-85.333333z" fill="#f4ea2a" p-id="2208"></path></svg>'
        }
    };

    const ROUTE_COLORS = {
        flight: '#3f6fd8',
        coach: '#8a5a14',
        train: '#7b4fb3',
        bus: '#0f8b8d',
        ferry: '#1b7fa6',
        driving: '#c94c2f',
        walking: '#2f8f46',
        others: '#4f5d55',
        default: '#4f5d55'
    };

    class ItineraryMap {
        constructor(containerId, itineraryId, cities, cityCandidates, inspireCityUrl, saveInspiredCandidatesUrlTemplate) {
            this.containerId = containerId;
            this.itineraryId = itineraryId;
            this.cities = Array.isArray(cities) ? cities : [];
            this.cityCandidates = cityCandidates && typeof cityCandidates === 'object' ? cityCandidates : {};
            this.inspireCityUrl = inspireCityUrl || '';
            this.saveInspiredCandidatesUrlTemplate = saveInspiredCandidatesUrlTemplate || '';
            this.activeInspiredCityId = '';
            this.latestInspiredSuggestions = [];
            this.map = null;
            this.layers = {};
            this.bounds = [];
            this.pickingTransportPoint = null;
            this.dom = this.readDom();
        }

        init() {
            if (typeof L === 'undefined') {
                this.showMapMessage('Map library did not load.');
                return;
            }

            const container = document.getElementById(this.containerId);
            if (!container) {
                return;
            }

            if (container._leaflet_id) {
                container._leaflet_id = null;
            }

            this.map = L.map(container, {
                doubleClickZoom: false,
                scrollWheelZoom: true,
                zoomControl: true
            }).setView(DEFAULT_VIEW.center, DEFAULT_VIEW.zoom);

            this.createPanes();
            this.createOverlayLayers();

            this.addBasemap();
            this.addLayerControl();
            this.renderSavedTasks();
            this.bindTaskForms();
            this.bindMapPicking();
            this.bindCityInspiration();

            window.requestAnimationFrame(() => this.map.invalidateSize());
        }

        readDom() {
            return {
                taskAdders: document.querySelectorAll('.day-task-adder'),
                candidateTaskAdders: document.querySelectorAll('.candidate-task-adder'),
                placeForms: document.querySelectorAll('.place-task-form'),
                transportForms: document.querySelectorAll('.transport-task-form'),
                taskEditors: document.querySelectorAll('.task-editor'),
                inspireButtons: document.querySelectorAll('.inspire-city-button'),
                inspireModal: document.getElementById('city-inspiration-modal'),
                inspireList: document.getElementById('city-inspiration-list'),
                inspireSubtitle: document.getElementById('city-inspiration-subtitle'),
                inspireSaveButton: document.querySelector('[data-save-inspiration]'),
                inspireCloseButton: document.querySelector('[data-close-inspiration]')
            };
        }

        bindCityInspiration() {
            this.dom.inspireButtons.forEach(button => {
                button.addEventListener('click', () => this.fetchCityInspiration(button));
            });

            if (this.dom.inspireCloseButton) {
                this.dom.inspireCloseButton.addEventListener('click', () => this.closeInspirationModal());
            }

            if (this.dom.inspireSaveButton) {
                this.dom.inspireSaveButton.addEventListener('click', () => this.saveInspiredSuggestionsToCandidates());
            }

            if (this.dom.inspireModal) {
                this.dom.inspireModal.addEventListener('click', event => {
                    if (event.target === this.dom.inspireModal) {
                        this.closeInspirationModal();
                    }
                });
            }

            document.addEventListener('keydown', event => {
                if (event.key === 'Escape' && this.dom.inspireModal && !this.dom.inspireModal.hidden) {
                    this.closeInspirationModal();
                }
            });
        }

        inspirationInput(button) {
            const fieldId = button.dataset.cityInput;
            if (fieldId) {
                const directTarget = document.getElementById(fieldId);
                if (directTarget) {
                    return directTarget;
                }
            }

            const form = button.closest('form');
            return form ? form.querySelector('input[name="name"]') : null;
        }

        async fetchCityInspiration(button) {
            const cityInput = this.inspirationInput(button);
            const cityName = cityInput ? cityInput.value.trim() : '';
            const cityId = String(button.dataset.cityId || '').trim();
            this.activeInspiredCityId = cityId;

            if (!cityName) {
                this.showMapMessage('Enter a city name first, then click Inspire Me.');
                return;
            }

            if (!this.inspireCityUrl) {
                this.showMapMessage('City inspiration endpoint is not configured.');
                return;
            }

            const originalText = button.textContent;
            button.disabled = true;
            button.textContent = 'Inspiring...';
            this.openInspirationModal(cityName, [], cityId);
            this.renderInspirationMessage('Loading suggestions...');

            try {
                const response = await fetch(this.inspireCityUrl, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': this.getCookie('csrftoken')
                    },
                    body: JSON.stringify({ city: cityName })
                });
                const payload = await this.readJsonResponse(response);
                if (!response.ok) {
                    throw new Error(payload.error || 'Could not load city inspiration.');
                }

                const suggestions = Array.isArray(payload.suggestions)
                    ? payload.suggestions
                    : (payload.activities || []).map(activity => ({ name: activity, task_type: 'spot' }));
                this.openInspirationModal(payload.city || cityName, suggestions, cityId);
            } catch (error) {
                this.showMapMessage(error.message);
                this.openInspirationModal(cityName, [], cityId);
                this.renderInspirationMessage(`Could not load suggestions: ${error.message}`);
            } finally {
                button.disabled = false;
                button.textContent = originalText;
            }
        }

        renderInspirationMessage(message) {
            if (!this.dom.inspireList) {
                return;
            }

            this.dom.inspireList.replaceChildren();
            const item = document.createElement('li');
            item.className = 'city-inspiration-list__item';
            item.textContent = message;
            this.dom.inspireList.appendChild(item);
        }

        selectedInspiredSuggestions() {
            if (!this.dom.inspireList || !Array.isArray(this.latestInspiredSuggestions)) {
                return [];
            }

            const selected = [];
            this.dom.inspireList.querySelectorAll('.city-inspiration-pick:checked').forEach(checkbox => {
                const index = Number.parseInt(checkbox.dataset.suggestionIndex || '', 10);
                if (!Number.isFinite(index)) {
                    return;
                }
                const suggestion = this.latestInspiredSuggestions[index];
                if (suggestion) {
                    selected.push(suggestion);
                }
            });
            return selected;
        }

        displayTaskType(taskType) {
            const key = this.normalizeTaskType(taskType);
            if (key === 'fb') {
                return 'Food & Beverage';
            }
            if (key === 'transport') {
                return 'Transportation';
            }
            return 'Tourist Spot';
        }

        renderCandidateTaskItem(candidate) {
            const item = document.createElement('li');
            item.className = 'candidate-task-item';

            const top = document.createElement('div');
            top.className = 'candidate-task-item__top';
            const copy = document.createElement('div');
            copy.className = 'candidate-task-copy';

            const type = document.createElement('p');
            type.className = 'task-type';
            type.textContent = candidate.type_label || this.displayTaskType(candidate.type);
            copy.appendChild(type);

            const title = document.createElement('p');
            title.className = 'task-title';
            title.textContent = candidate.label || (candidate.fields && candidate.fields.name) || 'Candidate';
            copy.appendChild(title);

            const fields = candidate.fields || {};
            if (fields.estimated_cost) {
                const cost = document.createElement('p');
                cost.className = 'task-detail-line';
                cost.textContent = `Estimated cost: ${fields.estimated_cost}`;
                copy.appendChild(cost);
            }
            if (fields.description) {
                const description = document.createElement('p');
                description.textContent = fields.description;
                copy.appendChild(description);
            }

            top.appendChild(copy);
            item.appendChild(top);
            return item;
        }

        appendSavedCandidatesToPanel(cityId, candidates) {
            if (!Array.isArray(candidates) || !candidates.length) {
                return;
            }

            const cityBlock = document.querySelector(`.city-block[data-city-id="${cityId}"]`);
            const panel = cityBlock ? cityBlock.querySelector('.candidate-task-panel') : null;
            if (!panel) {
                return;
            }

            const emptyMessage = Array.from(panel.children).find(child => child.matches && child.matches('p.meta'));
            if (emptyMessage) {
                emptyMessage.remove();
            }

            let list = panel.querySelector('.candidate-task-list');
            if (!list) {
                list = document.createElement('ul');
                list.className = 'candidate-task-list';
                const adder = panel.querySelector('.candidate-task-adder');
                panel.insertBefore(list, adder || null);
            }

            candidates.forEach(candidate => {
                list.appendChild(this.renderCandidateTaskItem(candidate));
            });
        }

        saveEndpointForCity(cityId) {
            if (!this.saveInspiredCandidatesUrlTemplate || !cityId) {
                return '';
            }

            return this.saveInspiredCandidatesUrlTemplate.replace('999999', String(cityId));
        }

        refreshCandidateSelectorsForCity(cityId) {
            this.dom.taskAdders.forEach(adder => {
                const selector = adder.querySelector('.candidate-task-selector');
                const typeSelector = adder.querySelector('.day-task-type-selector');
                if (!selector || String(selector.dataset.cityId) !== String(cityId) || !typeSelector) {
                    return;
                }

                this.refreshCandidateSelector(adder, typeSelector.value);
            });
        }

        async saveInspiredSuggestionsToCandidates() {
            const cityId = this.activeInspiredCityId;
            const suggestions = this.selectedInspiredSuggestions();
            if (!cityId || !suggestions.length) {
                this.showMapMessage('Select at least one suggestion to save.');
                return;
            }

            const url = this.saveEndpointForCity(cityId);
            if (!url) {
                this.showMapMessage('Candidate save endpoint is not configured.');
                return;
            }

            const button = this.dom.inspireSaveButton;
            const originalText = button ? button.textContent : '';
            if (button) {
                button.disabled = true;
                button.textContent = 'Saving...';
            }

            try {
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': this.getCookie('csrftoken')
                    },
                    body: JSON.stringify({ suggestions })
                });
                const payload = await this.readJsonResponse(response);
                if (!response.ok) {
                    throw new Error(payload.error || 'Could not save suggestions to candidate tasks.');
                }

                const key = String(payload.city_id || cityId);
                const created = Array.isArray(payload.candidates) ? payload.candidates : [];
                if (!this.cityCandidates[key]) {
                    this.cityCandidates[key] = [];
                }
                this.cityCandidates[key] = this.cityCandidates[key].concat(created);
                this.refreshCandidateSelectorsForCity(key);
                this.appendSavedCandidatesToPanel(key, created);
                this.showMapMessage(`Saved ${created.length} inspired suggestions to candidate tasks.`);
            } catch (error) {
                this.showMapMessage(error.message);
            } finally {
                if (button) {
                    button.disabled = false;
                    button.textContent = originalText;
                }
            }
        }

        dayOptionsForCity(cityId) {
            if (!cityId) {
                return [];
            }

            const city = this.cities.find(item => String(item.id) === String(cityId));
            if (!city || !Array.isArray(city.days)) {
                return [];
            }

            return city.days.map(day => ({
                id: String(day.id),
                label: `Day ${day.day_number}`
            }));
        }

        normalizeTaskType(taskType) {
            const value = String(taskType || 'spot').toLowerCase();
            return ['spot', 'fb', 'transport'].includes(value) ? value : 'spot';
        }

        applySuggestionToDayForm(suggestion, dayId, dayLabel) {
            const cityId = this.activeInspiredCityId;
            const taskType = this.normalizeTaskType(suggestion.task_type);
            if (!cityId || !dayId) {
                this.showMapMessage('Choose a city day first.');
                return;
            }

            const cityBlock = document.querySelector(`.city-block[data-city-id="${cityId}"]`);
            const dayBlock = cityBlock ? cityBlock.querySelector(`.day-block[data-day-id="${dayId}"]`) : null;
            const dayAdder = dayBlock ? dayBlock.querySelector('.day-task-adder') : null;
            if (!dayAdder) {
                this.showMapMessage('Task adder is not available for that day. Switch to Task Planning first.');
                return;
            }

            dayAdder.open = true;
            const typeSelector = dayAdder.querySelector('.day-task-type-selector');
            if (typeSelector) {
                typeSelector.value = taskType;
                typeSelector.dispatchEvent(new Event('change', { bubbles: true }));
            }

            const panel = dayAdder.querySelector(`.task-form[data-task-type="${taskType}"]`);
            const form = panel ? panel.querySelector('form') : null;
            if (!form) {
                this.showMapMessage('Could not open the selected day form.');
                return;
            }

            const setField = (name, value) => {
                if (value == null || value === '') {
                    return;
                }
                const field = form.elements[name];
                if (field) {
                    field.value = value;
                }
            };

            this.activateTaskForm(form);
            setField('name', suggestion.name || '');
            setField('description', suggestion.description || '');
            setField('estimated_cost', suggestion.estimated_cost || '');
            setField('address', suggestion.address || '');

            if (taskType === 'transport') {
                setField('mode', suggestion.mode || '');
                setField('transportation_mode_id', suggestion.transportation_mode_id || '');
                setField('start_location_name', suggestion.start_location_name || '');
                setField('end_location_name', suggestion.end_location_name || '');
            }

            form.scrollIntoView({ behavior: 'smooth', block: 'center' });
            this.showMapMessage(`Filled ${taskType.toUpperCase()} form for ${dayLabel}. Add location details and save.`);
        }

        suggestionActionRow(suggestion, dayOptions) {
            const row = document.createElement('div');
            row.className = 'city-inspiration-actions';

            const select = document.createElement('select');
            select.className = 'city-inspiration-day-select';
            dayOptions.forEach(option => {
                select.appendChild(new Option(option.label, option.id));
            });

            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'button button--small';
            button.textContent = 'Fill Day Form';
            button.addEventListener('click', () => {
                const selectedOption = select.options[select.selectedIndex];
                const dayLabel = selectedOption ? selectedOption.text : 'selected day';
                this.applySuggestionToDayForm(suggestion, select.value, dayLabel);
            });

            row.appendChild(select);
            row.appendChild(button);
            return row;
        }

        openInspirationModal(cityName, suggestions, cityId = '') {
            if (!this.dom.inspireModal || !this.dom.inspireList || !this.dom.inspireSubtitle) {
                return;
            }

            this.activeInspiredCityId = String(cityId || this.activeInspiredCityId || '');
            const dayOptions = this.dayOptionsForCity(this.activeInspiredCityId);

            this.dom.inspireSubtitle.textContent = dayOptions.length
                ? `Ideas to do in ${cityName || 'this city'}. Choose one and fill a day form.`
                : `Ideas to do in ${cityName || 'this city'}`;
            this.dom.inspireList.replaceChildren();
            const normalizedSuggestions = Array.isArray(suggestions) ? suggestions : [];
            this.latestInspiredSuggestions = normalizedSuggestions;

            if (!normalizedSuggestions.length) {
                this.renderInspirationMessage('No activities were returned. Try again.');
            } else {
                normalizedSuggestions.forEach((suggestion, index) => {
                    const item = document.createElement('li');
                    item.className = 'city-inspiration-list__item';

                    const pickRow = document.createElement('label');
                    pickRow.className = 'city-inspiration-pick-row';
                    const checkbox = document.createElement('input');
                    checkbox.type = 'checkbox';
                    checkbox.className = 'city-inspiration-pick';
                    checkbox.dataset.suggestionIndex = String(index);
                    const pickText = document.createElement('span');
                    pickText.textContent = 'Select for candidate tasks';
                    pickRow.appendChild(checkbox);
                    pickRow.appendChild(pickText);
                    item.appendChild(pickRow);

                    const taskType = String(suggestion.task_type || 'spot').toUpperCase();
                    const taskName = suggestion.name || 'Untitled suggestion';
                    const estimated = suggestion.estimated_cost ? ` | est: ${suggestion.estimated_cost}` : '';
                    const description = suggestion.description ? ` - ${suggestion.description}` : '';

                    const summary = document.createElement('p');
                    summary.className = 'city-inspiration-summary';
                    summary.textContent = `[${taskType}] ${taskName}${estimated}${description}`;
                    item.appendChild(summary);

                    if (dayOptions.length) {
                        item.appendChild(this.suggestionActionRow(suggestion, dayOptions));
                    }
                    this.dom.inspireList.appendChild(item);
                });
            }

            this.dom.inspireModal.hidden = false;
        }

        closeInspirationModal() {
            if (this.dom.inspireModal) {
                this.dom.inspireModal.hidden = true;
            }
        }

        createPanes() {
            const routePane = this.map.createPane('transportRoutes');
            routePane.style.zIndex = 620;
            routePane.style.pointerEvents = 'auto';
        }

        createOverlayLayers() {
            this.layers.tourist = L.layerGroup().addTo(this.map);
            this.layers.food = L.layerGroup().addTo(this.map);
            this.layers.transport = L.layerGroup().addTo(this.map);
            this.layers.accommodation = L.layerGroup().addTo(this.map);
            this.layers.draft = L.layerGroup().addTo(this.map);
        }

        addBasemap() {
            const tileLayer = L.tileLayer(BASEMAP.url, BASEMAP.options);
            tileLayer.on('tileerror', () => {
                this.showMapMessage('Map tiles are not loading. Saved places and routes can still be edited.');
            });
            tileLayer.on('load', () => {
                this.clearMapMessage();
            });
            tileLayer.addTo(this.map);
        }

        addLayerControl() {
            const overlays = {
                Tourist: this.layers.tourist,
                'F&amp;B': this.layers.food,
                Transport: this.layers.transport,
                Accommodation: this.layers.accommodation
            };

            this.layerControl = L.control.layers(null, overlays, {
                collapsed: false,
                position: 'topright'
            }).addTo(this.map);
        }

        renderSavedTasks(options = {}) {
            const shouldFitBounds = options.fitBounds !== false;
            this.layers.tourist.clearLayers();
            this.layers.food.clearLayers();
            this.layers.transport.clearLayers();
            this.layers.accommodation.clearLayers();
            this.bounds = [];

            this.cities.forEach(city => {
                (city.days || []).forEach(day => {
                    if (day.accommodation_latitude && day.accommodation_longitude) {
                        this.renderTask({
                            type: 'accommodation',
                            latitude: day.accommodation_latitude,
                            longitude: day.accommodation_longitude,
                            name: day.accommodation_name || 'Accommodation',
                            description: day.accommodation_address || ''
                        }, city, day);
                    }
                    (day.tasks || []).forEach(task => this.renderTask(task, city, day));
                });
            });

            if (shouldFitBounds && this.bounds.length > 0) {
                this.map.fitBounds(this.bounds, {
                    padding: [38, 38],
                    maxZoom: 15
                });
            }
        }

        updateCities(cities) {
            this.cities = Array.isArray(cities) ? cities : [];
            this.renderSavedTasks({ fitBounds: false });
        }

        renderTask(task, city, day) {
            if (task.type === 'spot' || task.type === 'fb' || task.type === 'accommodation') {
                this.renderPlaceTask(task, city, day);
                return;
            }

            if (task.type === 'transport') {
                this.renderTransportTask(task, city, day);
            }
        }

        renderPlaceTask(task, city, day) {
            const latLng = this.toLatLng(task.latitude, task.longitude);
            if (!latLng) {
                return;
            }

            const style = TASK_STYLE[task.type] || TASK_STYLE.spot;
            const marker = L.marker(latLng, {
                icon: this.markerIcon(style.svgIcon, style.markerClass),
                keyboard: true,
                title: task.name || style.label
            }).bindPopup(this.popupHtml({
                title: task.name || style.label,
                eyebrow: `${city.name} - Day ${day.day_number}`,
                body: task.description,
                meta: style.label
            }), this.popupOptions());

            this.savedTaskLayer(task.type).addLayer(marker);
            this.bounds.push(latLng);
        }

        renderTransportTask(task, city, day) {
            const start = this.toLatLng(task.start_latitude, task.start_longitude);
            const end = this.toLatLng(task.end_latitude, task.end_longitude);
            if (!start || !end) {
                return;
            }

            const modeLabel = task.mode_label || task.mode || 'Transport';
            const color = ROUTE_COLORS[this.transportModeKey(task)] || ROUTE_COLORS.default;
            const popupHtml = this.popupHtml({
                title: modeLabel,
                eyebrow: `${city.name} - Day ${day.day_number}`,
                body: task.description,
                details: [
                    task.transportation_mode_id ? `Transportation mode ID: ${task.transportation_mode_id}` : '',
                    task.start_location_name ? `Start: ${task.start_location_name}` : '',
                    task.end_location_name ? `End: ${task.end_location_name}` : '',
                    task.departure_time ? `Departure: ${task.departure_time}` : '',
                    task.arrival_time ? `Arrival: ${task.arrival_time}` : '',
                    task.estimated_cost ? `Estimated cost: ${task.estimated_cost}` : ''
                ],
                meta: 'Transport route'
            });
            const routeHalo = L.polyline([start, end], {
                pane: 'transportRoutes',
                color: '#ffffff',
                opacity: 0.95,
                weight: 11,
                interactive: false,
                className: 'transport-route-halo'
            });
            const route = L.polyline([start, end], {
                pane: 'transportRoutes',
                color,
                opacity: 1,
                weight: 6,
                className: 'transport-route-line'
            }).bindPopup(popupHtml, this.popupOptions());

            this.layers.transport.addLayer(routeHalo);
            this.layers.transport.addLayer(route);
            this.layers.transport.addLayer(L.circleMarker(start, this.endpointStyle(color)).bindTooltip('Start'));
            this.layers.transport.addLayer(L.circleMarker(end, this.endpointStyle(color)).bindTooltip('End'));
            this.routeArrowPositions(start, end).forEach(point => {
                this.layers.transport.addLayer(L.marker(point, {
                    pane: 'transportRoutes',
                    icon: this.routeArrowIcon(color, this.routeAngle(start, end)),
                    interactive: false,
                    keyboard: false
                }));
            });
            this.bounds.push(start, end);
        }

        transportModeKey(task) {
            return String(task.mode || task.mode_label || '').trim().toLowerCase();
        }

        savedTaskLayer(taskType) {
            if (taskType === 'fb') {
                return this.layers.food;
            }
            if (taskType === 'transport') {
                return this.layers.transport;
            }
            if (taskType === 'accommodation') {
                return this.layers.accommodation;
            }
            return this.layers.tourist;
        }

        bindTaskForms() {
            this.activePlaceForm = null;
            this.activeTransportForm = null;

            this.dom.taskAdders.forEach(adder => {
                const selector = adder.querySelector('.day-task-type-selector');
                if (!selector) {
                    return;
                }

                selector.addEventListener('change', () => {
                    this.showDayTaskForm(adder, selector.value);
                    this.clearSelectedCandidate(adder);
                    this.refreshCandidateSelector(adder, selector.value);
                    this.clearDraftLayer();
                });

                adder.addEventListener('toggle', () => {
                    if (adder.open) {
                        this.showDayTaskForm(adder, selector.value);
                        this.refreshCandidateSelector(adder, selector.value);
                    }
                });

                this.showDayTaskForm(adder, selector.value);
                this.refreshCandidateSelector(adder, selector.value);

                const candidateSelector = adder.querySelector('.candidate-task-selector');
                if (candidateSelector) {
                    candidateSelector.addEventListener('change', () => {
                        if (candidateSelector.value) {
                            this.applySelectedCandidate(adder);
                            return;
                        }
                        this.clearSelectedCandidate(adder);
                        this.setCandidateStatus(adder, 'Starting with empty fields.');
                    });
                }
            });

            this.dom.candidateTaskAdders.forEach(adder => {
                const selector = adder.querySelector('.candidate-task-type-selector');
                if (!selector) {
                    return;
                }

                selector.addEventListener('change', () => {
                    this.showCandidateTaskForm(adder, selector.value);
                    this.clearDraftLayer();
                });

                adder.addEventListener('toggle', () => {
                    if (adder.open) {
                        this.showCandidateTaskForm(adder, selector.value);
                    }
                });

                this.showCandidateTaskForm(adder, selector.value);
            });

            this.dom.taskEditors.forEach(editor => {
                const form = editor.querySelector('form');
                editor.addEventListener('toggle', () => {
                    if (editor.open) {
                        this.activateTaskForm(form);
                    }
                });
                this.bindTaskEditForm(form, editor);
            });

            this.dom.placeForms.forEach(form => this.bindPlaceForm(form));
            this.dom.transportForms.forEach(form => this.bindTransportForm(form));
        }

        bindTaskEditForm(form, editor) {
            if (!form) {
                return;
            }

            form.addEventListener('submit', event => this.submitTaskEdit(event, form, editor));
        }

        async submitTaskEdit(event, form, editor) {
            event.preventDefault();
            this.activateTaskForm(form);

            const submitButton = form.querySelector('button[type="submit"]');
            const status = this.formStatus(form);
            if (submitButton) {
                submitButton.disabled = true;
            }
            status.classList.remove('task-edit-status--error');
            this.setStatus(status, 'Saving...');

            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    body: new FormData(form),
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': this.getCookie('csrftoken')
                    }
                });
                const payload = await this.readJsonResponse(response);
                if (!response.ok) {
                    throw new Error(payload.error || 'Task could not be saved.');
                }

                this.updateTaskSummary(form, payload.task);
                if (payload.cities) {
                    this.updateCities(payload.cities);
                }
                if (payload.total_estimated_cost) {
                    this.updateTotalCost(payload.total_estimated_cost);
                }
                this.clearDraftLayer();
                this.setStatus(status, payload.message || 'Saved.');
                if (editor) {
                    editor.open = false;
                }
                this.flashTaskItem(form);
            } catch (error) {
                status.classList.add('task-edit-status--error');
                this.setStatus(status, error.message);
            } finally {
                if (submitButton) {
                    submitButton.disabled = false;
                }
            }
        }

        async readJsonResponse(response) {
            const contentType = response.headers.get('content-type') || '';
            if (contentType.includes('application/json')) {
                return response.json();
            }
            return { error: response.ok ? '' : 'Task could not be saved.' };
        }

        formStatus(form) {
            let status = form.querySelector('.task-edit-status');
            if (!status) {
                status = document.createElement('p');
                status.className = 'field-help task-edit-status';
                status.setAttribute('aria-live', 'polite');
                form.appendChild(status);
            }
            return status;
        }

        updateTaskSummary(form, task) {
            if (!task) {
                return;
            }

            const item = form.closest('.task-item');
            const summary = item ? item.querySelector('[data-task-summary]') : null;
            if (!summary) {
                return;
            }

            const title = document.createElement('p');
            title.className = 'task-title';
            title.textContent = task.title || 'Task';
            summary.replaceChildren(title);

            (task.details || []).forEach(detail => {
                if (!detail) {
                    return;
                }

                const detailLine = document.createElement('p');
                detailLine.className = 'task-detail-line';
                detailLine.textContent = detail;
                summary.appendChild(detailLine);
            });

            if (task.coords) {
                const coords = document.createElement('p');
                coords.className = 'coords';
                coords.textContent = task.coords;
                summary.appendChild(coords);
            }

            if (task.description) {
                const description = document.createElement('p');
                description.textContent = task.description;
                summary.appendChild(description);
            }
        }

        updateTotalCost(totalCost) {
            const target = document.querySelector('[data-total-cost]');
            if (target) {
                target.textContent = totalCost;
            }
        }

        flashTaskItem(form) {
            const item = form.closest('.task-item');
            if (!item) {
                return;
            }

            item.classList.add('task-item--saved');
            window.setTimeout(() => {
                item.classList.remove('task-item--saved');
            }, 1200);
        }

        showDayTaskForm(adder, activeType) {
            const panels = adder.querySelectorAll('.task-form[data-task-type]');
            panels.forEach(panel => {
                panel.hidden = panel.dataset.taskType !== activeType;
            });

            const activePanel = adder.querySelector(`.task-form[data-task-type="${activeType}"]`);
            if (adder.open && activePanel) {
                this.activateTaskForm(activePanel.querySelector('form'));
            }
        }

        showCandidateTaskForm(adder, activeType) {
            const panels = adder.querySelectorAll('.candidate-form[data-task-type]');
            panels.forEach(panel => {
                panel.hidden = panel.dataset.taskType !== activeType;
            });

            const activePanel = adder.querySelector(`.candidate-form[data-task-type="${activeType}"]`);
            if (adder.open && activePanel) {
                this.activateTaskForm(activePanel.querySelector('form'));
            }
        }

        refreshCandidateSelector(adder, activeType) {
            const selector = adder.querySelector('.candidate-task-selector');
            if (!selector) {
                return;
            }

            const candidates = this.candidatesForCity(selector.dataset.cityId)
                .filter(candidate => candidate.type === activeType);
            selector.replaceChildren();

            if (!candidates.length) {
                selector.appendChild(new Option(`No ${this.taskTypeLabel(activeType).toLowerCase()} candidates saved`, ''));
                selector.disabled = true;
                this.setCandidateStatus(adder, `No ${this.taskTypeLabel(activeType).toLowerCase()} candidates saved for this city.`);
                return;
            }

            selector.disabled = false;
            selector.appendChild(new Option('Start with empty fields', ''));
            candidates.forEach(candidate => {
                selector.appendChild(new Option(candidate.label, String(candidate.id)));
            });
            const selectedCandidateId = this.selectedCandidateValue(adder);
            if (selectedCandidateId && candidates.some(candidate => String(candidate.id) === selectedCandidateId)) {
                selector.value = selectedCandidateId;
            }
            this.setCandidateStatus(adder, 'Choose a saved candidate to prefill this task.');
        }

        applySelectedCandidate(adder) {
            const selector = adder.querySelector('.candidate-task-selector');
            const typeSelector = adder.querySelector('.day-task-type-selector');
            if (!selector || !typeSelector || !selector.value) {
                return;
            }

            const candidate = this.candidatesForCity(selector.dataset.cityId)
                .find(item => String(item.id) === selector.value);
            if (!candidate) {
                return;
            }

            if (candidate.type !== typeSelector.value) {
                typeSelector.value = candidate.type;
                this.showDayTaskForm(adder, candidate.type);
                this.refreshCandidateSelector(adder, candidate.type);
                selector.value = String(candidate.id);
            }

            const activePanel = adder.querySelector(`.task-form[data-task-type="${candidate.type}"]`);
            const form = activePanel ? activePanel.querySelector('form') : null;
            if (!form) {
                return;
            }

            this.fillFormFields(form, candidate.fields || {});
            this.setSelectedCandidate(adder, form, candidate.id);
            this.activateTaskForm(form);
            this.previewCandidateOnMap(form, candidate);
            this.setCandidateStatus(adder, `Filled from ${candidate.label}. Add any missing details before saving.`);
        }

        selectedCandidateValue(adder) {
            const input = Array.from(adder.querySelectorAll('.selected-candidate-input'))
                .find(candidateInput => candidateInput.value);
            return input ? input.value : '';
        }

        setSelectedCandidate(adder, form, candidateId) {
            this.clearSelectedCandidate(adder);
            let input = form.querySelector('.selected-candidate-input');
            if (!input) {
                input = document.createElement('input');
                input.type = 'hidden';
                input.name = 'candidate_task';
                input.className = 'selected-candidate-input';
                form.appendChild(input);
            }
            input.value = String(candidateId);
        }

        clearSelectedCandidate(adder) {
            adder.querySelectorAll('.selected-candidate-input').forEach(input => {
                input.value = '';
            });
        }

        candidatesForCity(cityId) {
            return this.cityCandidates[String(cityId)] || [];
        }

        taskTypeLabel(taskType) {
            const style = TASK_STYLE[taskType];
            return style ? style.label : 'Task';
        }

        fillFormFields(form, fields) {
            Object.entries(fields).forEach(([name, value]) => {
                const element = form.elements[name];
                if (element) {
                    element.value = this.isCoordinateField(name) ? this.roundCoordinate(value) : (value == null ? '' : value);
                }
            });
        }

        previewCandidateOnMap(form, candidate) {
            if (candidate.type === 'spot' || candidate.type === 'fb' || candidate.type === 'accommodation') {
                const latInput = form.querySelector('[name="latitude"], [name="accommodation_latitude"]');
                const lngInput = form.querySelector('[name="longitude"], [name="accommodation_longitude"]');
                const latLng = this.toLatLng(
                    latInput ? latInput.value : null,
                    lngInput ? lngInput.value : null
                );
                if (latLng) {
                    this.showDraftMarker(latLng, candidate.label, candidate.type);
                    this.map.setView(latLng, 14);
                } else {
                    this.clearDraftLayer();
                }
                return;
            }

            if (candidate.type === 'transport') {
                this.refreshDraftTransport(form);
            }
        }

        setCandidateStatus(adder, message) {
            const status = adder.querySelector('.candidate-prefill-status');
            this.setStatus(status, message);
        }

        activateTaskForm(form) {
            if (!form) {
                return;
            }

            if (form.classList.contains('place-task-form')) {
                this.activePlaceForm = form;
                this.activeTransportForm = null;
                this.pickingTransportPoint = null;
                return;
            }

            if (form.classList.contains('transport-task-form')) {
                this.activeTransportForm = form;
                this.activePlaceForm = null;
            }
        }

        bindPlaceForm(form) {
            const controls = this.getPlaceControls(form);
            if (!controls.searchButton || !controls.searchInput || !controls.results) {
                return;
            }

            form.addEventListener('focusin', () => this.activateTaskForm(form));
            form.addEventListener('click', () => this.activateTaskForm(form));
            controls.searchButton.addEventListener('click', () => this.searchPlace(form));
            controls.searchInput.addEventListener('keydown', event => {
                if (event.key === 'Enter') {
                    event.preventDefault();
                    this.searchPlace(form);
                }
            });
        }

        getPlaceControls(form) {
            return {
                form,
                searchButton: form.querySelector('.location-search-button'),
                searchInput: form.querySelector('.location-search-input'),
                results: form.querySelector('.search-results'),
                status: form.querySelector('.location-status')
            };
        }

        async searchPlace(form) {
            this.activateTaskForm(form);
            const controls = this.getPlaceControls(form);
            const query = controls.searchInput.value.trim();
            if (!query) {
                this.setStatus(controls.status, 'Enter a place name first.');
                return;
            }

            controls.results.textContent = 'Searching...';
            this.setStatus(controls.status, 'Searching for matching places.');

            try {
                const response = await fetch('/itinerary/geocode/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': this.getCookie('csrftoken')
                    },
                    body: JSON.stringify({ query })
                });
                const payload = await response.json();
                if (!response.ok) {
                    throw new Error(payload.error || 'Location search failed.');
                }

                const results = payload.results || [];
                this.renderSearchResults(form, results);
                if (results.length > 0) {
                    this.applyPlaceResult(form, results[0], false);
                    this.setStatus(controls.status, 'Using the first result. Pick another result below if needed.');
                }
            } catch (error) {
                controls.results.textContent = '';
                this.setStatus(controls.status, error.message);
            }
        }

        renderSearchResults(form, results) {
            const controls = this.getPlaceControls(form);
            controls.results.replaceChildren();

            if (!results.length) {
                controls.results.textContent = 'No results found.';
                return;
            }

            results.forEach(result => {
                const latLng = this.toLatLng(result.lat, result.lon);
                const rounded = latLng ? this.roundLatLng(latLng) : null;
                const coordinateLabel = rounded ? `${rounded.lat}, ${rounded.lng}` : `${result.lat}, ${result.lon}`;
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'search-result';
                button.textContent = `${result.display_name} (${coordinateLabel})`;
                button.addEventListener('click', () => this.applyPlaceResult(form, result, true));
                controls.results.appendChild(button);
            });
        }

        applyPlaceResult(form, result, clearResults) {
            this.activateTaskForm(form);
            const latLng = this.toLatLng(result.lat, result.lon);
            if (!latLng) {
                return;
            }

            const controls = this.getPlaceControls(form);
            const type = form.dataset.placeType;
            const rounded = this.roundLatLng(latLng);
            this.setPlaceFields(controls.form, rounded.lat, rounded.lng, result.display_name || '');
            this.showDraftMarker(rounded, result.display_name || 'Selected place', type);
            this.map.setView(rounded, 14);
            this.setStatus(controls.status, `Selected ${result.display_name}`);

            if (clearResults) {
                controls.results.replaceChildren();
            }
        }

        bindMapPicking() {
            this.map.on('dblclick', event => {
                if (this.activeTransportForm && this.pickingTransportPoint) {
                    this.pickTransportPoint(event.latlng);
                    return;
                }

                if (this.activePlaceForm) {
                    this.pickPlaceFromMap(this.activePlaceForm, event.latlng);
                }
            });
        }

        pickPlaceFromMap(form, latLng) {
            const controls = this.getPlaceControls(form);
            if (!controls.form) {
                return;
            }

            const type = form.dataset.placeType;
            const rounded = this.roundLatLng(latLng);
            const label = `Manual pick: ${rounded.lat}, ${rounded.lng}`;
            this.setPlaceFields(controls.form, rounded.lat, rounded.lng, label);
            this.showDraftMarker(rounded, label, type);
            this.setStatus(controls.status, label);
        }

        bindTransportForm(form) {
            form.addEventListener('focusin', () => this.activateTaskForm(form));
            form.addEventListener('click', () => this.activateTaskForm(form));

            form.querySelectorAll('.pick-transport-point').forEach(button => {
                button.addEventListener('click', () => {
                    this.activeTransportForm = form;
                    this.activePlaceForm = null;
                    this.pickingTransportPoint = button.dataset.transportPoint;
                    const status = form.querySelector('.transport-location-status');
                    const pointLabel = this.pickingTransportPoint === 'start' ? 'start' : 'end';
                    this.setStatus(status, `Double-click the map to set the transport ${pointLabel} point.`);
                });

            });
        }

        pickTransportPoint(latLng) {
            const form = this.activeTransportForm;
            if (!form) {
                return;
            }

            const rounded = this.roundLatLng(latLng);
            const prefix = this.pickingTransportPoint;
            const status = form.querySelector('.transport-location-status');

            if (prefix === 'start') {
                form.elements.start_latitude.value = rounded.lat;
                form.elements.start_longitude.value = rounded.lng;
                this.setStatus(status, `Start set at ${rounded.lat}, ${rounded.lng}.`);
            } else {
                form.elements.end_latitude.value = rounded.lat;
                form.elements.end_longitude.value = rounded.lng;
                this.setStatus(status, `End set at ${rounded.lat}, ${rounded.lng}.`);
            }

            this.pickingTransportPoint = null;
            this.refreshDraftTransport(form);
        }

        refreshDraftTransport(form) {
            if (!form) {
                return;
            }

            this.clearDraftLayer();
            const start = this.toLatLng(form.elements.start_latitude.value, form.elements.start_longitude.value);
            const end = this.toLatLng(form.elements.end_latitude.value, form.elements.end_longitude.value);

            if (start) {
                L.marker(start, {
                    icon: this.markerIcon('A', 'map-marker--transport map-marker--draft')
                }).bindPopup(this.popupHtml({
                    title: 'Transport start',
                    meta: 'Draft route'
                }), this.popupOptions()).addTo(this.layers.draft);
            }

            if (end) {
                L.marker(end, {
                    icon: this.markerIcon('B', 'map-marker--transport map-marker--draft')
                }).bindPopup(this.popupHtml({
                    title: 'Transport end',
                    meta: 'Draft route'
                }), this.popupOptions()).addTo(this.layers.draft);
            }

            if (!start || !end) {
                return;
            }

            L.polyline([start, end], {
                color: ROUTE_COLORS.default,
                dashArray: '7 7',
                weight: 4
            }).addTo(this.layers.draft);
        }

        showDraftMarker(latLng, label, type) {
            this.clearDraftLayer();
            const style = TASK_STYLE[type] || TASK_STYLE.spot;
            L.marker(latLng, {
                icon: this.markerIcon(style.svgIcon, `${style.markerClass} map-marker--draft`)
            }).bindPopup(this.popupHtml({
                title: label,
                meta: 'Selected location'
            }), this.popupOptions()).addTo(this.layers.draft).openPopup();
        }

        clearDraftLayer() {
            if (this.layers.draft) {
                this.layers.draft.clearLayers();
            }
        }

        setPlaceFields(form, lat, lng, address) {
            const rounded = this.roundLatLng({ lat, lng });
            const latField = form.querySelector('[name="latitude"], [name="accommodation_latitude"]');
            const lngField = form.querySelector('[name="longitude"], [name="accommodation_longitude"]');
            const addressField = form.querySelector('[name="address"], [name="accommodation_address"]');
            const nameField = form.querySelector('[name="name"], [name="accommodation_name"]');

            if (latField) latField.value = rounded.lat;
            if (lngField) lngField.value = rounded.lng;
            if (addressField) addressField.value = address;
            if (nameField && !nameField.value && address) {
                // only fill name if it's currently empty
                nameField.value = address.split(',')[0];
            }
        }

        markerIcon(svg, className) {
            return L.divIcon({
                className: `map-marker ${className}`,
                html: `<span>${svg}</span>`,
                iconSize: [36, 36],
                iconAnchor: [18, 36],
                popupAnchor: [0, -36]
            });
        }

        endpointStyle(color) {
            return {
                pane: 'transportRoutes',
                radius: 6,
                color,
                fillColor: '#ffffff',
                fillOpacity: 1,
                opacity: 1,
                weight: 3
            };
        }

        routeArrowIcon(color, angle) {
            return L.divIcon({
                className: 'transport-direction-icon',
                html: `<span class="transport-direction-arrow" style="--arrow-color: ${color}; transform: rotate(${angle}deg);"></span>`,
                iconSize: [24, 24],
                iconAnchor: [12, 12]
            });
        }

        routeArrowPositions(start, end) {
            const distance = this.map.distance(start, end);
            const stops = distance > 6000 ? [0.35, 0.65] : [0.5];
            return stops.map(stop => this.interpolateLatLng(start, end, stop));
        }

        routeAngle(start, end) {
            const latDelta = end.lat - start.lat;
            const lngDelta = end.lng - start.lng;
            return Math.atan2(-latDelta, lngDelta) * (180 / Math.PI);
        }

        interpolateLatLng(start, end, progress) {
            return L.latLng(
                start.lat + ((end.lat - start.lat) * progress),
                start.lng + ((end.lng - start.lng) * progress)
            );
        }

        popupHtml({ title, eyebrow, body, details, meta }) {
            const safeTitle = this.escapeHtml(title || 'Itinerary item');
            const safeEyebrow = this.escapeHtml(eyebrow || '');
            const safeMeta = this.escapeHtml(meta || '');
            const safeBody = body ? `<p>${this.escapeHtml(body)}</p>` : '';
            const detailsMarkup = (details || [])
                .filter(Boolean)
                .map(detail => `<span>${this.escapeHtml(detail)}</span>`)
                .join('');

            return `
                <div class="map-popup">
                    <strong>${safeTitle}</strong>
                    <span>${safeEyebrow}</span>
                    ${detailsMarkup}
                    ${safeBody}
                    <em>${safeMeta}</em>
                </div>
            `;
        }

        popupOptions() {
            return {
                className: 'glass-map-popup',
                maxWidth: 280,
                minWidth: 180
            };
        }

        toLatLng(lat, lng) {
            const latitude = parseFloat(lat);
            const longitude = parseFloat(lng);
            if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
                return null;
            }
            return L.latLng(latitude, longitude);
        }

        roundLatLng(latLng) {
            return {
                lat: this.roundCoordinate(latLng.lat),
                lng: this.roundCoordinate(latLng.lng)
            };
        }

        roundCoordinate(value) {
            if (value == null || value === '') {
                return '';
            }

            const coordinate = Number(value);
            return Number.isFinite(coordinate) ? coordinate.toFixed(4) : value;
        }

        isCoordinateField(name) {
            return [
                'latitude',
                'longitude',
                'start_latitude',
                'start_longitude',
                'end_latitude',
                'end_longitude'
            ].includes(name);
        }

        setStatus(element, message) {
            if (element) {
                element.textContent = message;
            }
        }

        showMapMessage(message) {
            const container = document.getElementById(this.containerId);
            if (!container) {
                return;
            }

            let messageBox = container.querySelector('.map-message');
            if (!messageBox) {
                messageBox = document.createElement('div');
                messageBox.className = 'map-message';
                container.appendChild(messageBox);
            }
            messageBox.textContent = message;
        }

        clearMapMessage() {
            const container = document.getElementById(this.containerId);
            const messageBox = container ? container.querySelector('.map-message') : null;
            if (messageBox) {
                messageBox.remove();
            }
        }

        escapeHtml(value) {
            return String(value)
                .replaceAll('&', '&amp;')
                .replaceAll('<', '&lt;')
                .replaceAll('>', '&gt;')
                .replaceAll('"', '&quot;')
                .replaceAll("'", '&#039;');
        }

        getCookie(name) {
            let cookieValue = null;
            if (document.cookie && document.cookie !== '') {
                const cookies = document.cookie.split(';');
                for (let i = 0; i < cookies.length; i++) {
                    const cookie = cookies[i].trim();
                    if (cookie.substring(0, name.length + 1) === `${name}=`) {
                        cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                        break;
                    }
                }
            }
            return cookieValue;
        }
    }

    window.initMap = function initMap(itineraryId, initialCities, initialCandidateTasks, inspireCityUrl, saveInspiredCandidatesUrlTemplate) {
        if (window.itineraryMap && window.itineraryMap.map) {
            window.itineraryMap.map.remove();
        }

        const controller = new ItineraryMap('mapid', itineraryId, initialCities, initialCandidateTasks, inspireCityUrl, saveInspiredCandidatesUrlTemplate);
        controller.init();
        window.itineraryMap = controller;
        return controller;
    };
})();
