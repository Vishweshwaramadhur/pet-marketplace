/* =============================================================
   location_picker.js
   Shared Leaflet.js map picker for upload_pet / edit_pet pages.
   ============================================================= */

(function () {
    var latInput  = document.getElementById('latitude');
    var lngInput  = document.getElementById('longitude');
    var statusEl  = document.getElementById('location-status');
    var gpsBtn    = document.getElementById('get-location-btn');
    var mapBtn    = document.getElementById('open-map-btn');

    if (!latInput || !lngInput) return;

    // ── Helpers ──────────────────────────────────────────────
    function setCoords(lat, lng) {
        latInput.value = parseFloat(lat).toFixed(7);
        lngInput.value = parseFloat(lng).toFixed(7);
        if (statusEl) {
            statusEl.innerHTML =
                '<span class="text-success fw-semibold">' +
                '&#10003; Lat: ' + latInput.value + ',&nbsp; Lng: ' + lngInput.value +
                '</span>';
        }
        if (gpsBtn) {
            gpsBtn.className = gpsBtn.className
                .replace('btn-outline-primary', 'btn-outline-success')
                .replace('btn-outline-danger',  'btn-outline-success');
        }
    }

    // ── GPS button ────────────────────────────────────────────
    if (gpsBtn) {
        gpsBtn.addEventListener('click', function () {
            if (!navigator.geolocation) {
                if (statusEl) statusEl.innerHTML =
                    '<span class="text-danger">Geolocation not supported by your browser.</span>';
                return;
            }
            gpsBtn.disabled = true;
            gpsBtn.innerHTML =
                '<span class="spinner-border spinner-border-sm me-2" role="status"></span>Getting…';

            navigator.geolocation.getCurrentPosition(
                function (pos) {
                    setCoords(pos.coords.latitude, pos.coords.longitude);
                    gpsBtn.disabled = false;
                    gpsBtn.innerHTML =
                        '<i class="bi bi-check-circle-fill me-2"></i>Location Updated';
                },
                function (err) {
                    gpsBtn.disabled = false;
                    gpsBtn.className = gpsBtn.className
                        .replace('btn-outline-success', 'btn-outline-danger');
                    gpsBtn.innerHTML =
                        '<i class="bi bi-geo-alt-fill me-2"></i>Retry GPS';
                    var msg = 'Could not get location.';
                    if (err.code === 1)
                        msg = 'Permission denied &mdash; allow location access in browser settings.';
                    else if (err.code === 2)
                        msg = 'Location unavailable &mdash; check GPS / network.';
                    else if (err.code === 3)
                        msg = 'Request timed out &mdash; please retry.';
                    if (statusEl) statusEl.innerHTML =
                        '<span class="text-danger">' + msg + '</span>';
                },
                { enableHighAccuracy: true, timeout: 12000 }
            );
        });
    }

    // ── Map picker ────────────────────────────────────────────
    var mapModal     = document.getElementById('map-modal');
    var mapConfirmBtn= document.getElementById('map-confirm-btn');
    var mapSearchIn  = document.getElementById('map-search-input');
    var mapSearchBtn = document.getElementById('map-search-btn');
    var mapStatusEl  = document.getElementById('map-status');

    var leafletMap   = null;
    var marker       = null;
    var pickedLat    = null;
    var pickedLng    = null;

    // Centre: existing coords → India fallback
    var initLat  = parseFloat(latInput.value) || 20.5937;
    var initLng  = parseFloat(lngInput.value) || 78.9629;
    var initZoom = (latInput.value && lngInput.value) ? 13 : 5;

    if (mapBtn && mapModal) {
        mapBtn.addEventListener('click', function () {
            mapModal.style.display = 'flex';

            // Delay init so the browser repaints the modal first (fixes blank map)
            setTimeout(function () {
                if (!leafletMap) {
                    leafletMap = L.map('leaflet-map').setView([initLat, initLng], initZoom);
                    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
                        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
                        maxZoom: 19
                    }).addTo(leafletMap);

                    // Place initial marker if coords already exist
                    if (latInput.value && lngInput.value) {
                        pickedLat = initLat;
                        pickedLng = initLng;
                        marker = L.marker([initLat, initLng], { draggable: true }).addTo(leafletMap);
                        bindDrag();
                        if (mapStatusEl) mapStatusEl.textContent =
                            'Current location shown. Click map or drag pin to change.';
                    }

                    leafletMap.on('click', function (e) {
                        placeMarker(e.latlng.lat, e.latlng.lng);
                    });
                } else {
                    leafletMap.invalidateSize();
                }
            }, 150);
        });
    }

    function placeMarker(lat, lng) {
        pickedLat = lat;
        pickedLng = lng;
        if (marker) {
            marker.setLatLng([lat, lng]);
        } else {
            marker = L.marker([lat, lng], { draggable: true }).addTo(leafletMap);
            bindDrag();
        }
        leafletMap.panTo([lat, lng]);
        if (mapStatusEl) mapStatusEl.textContent =
            'Pin at ' + lat.toFixed(5) + ', ' + lng.toFixed(5) +
            ' \u2014 click Confirm to use this location.';
    }

    function bindDrag() {
        marker.on('dragend', function (e) {
            var ll = e.target.getLatLng();
            pickedLat = ll.lat;
            pickedLng = ll.lng;
            if (mapStatusEl) mapStatusEl.textContent =
                'Pin at ' + ll.lat.toFixed(5) + ', ' + ll.lng.toFixed(5) +
                ' \u2014 click Confirm to use this location.';
        });
    }

    // Confirm button
    if (mapConfirmBtn) {
        mapConfirmBtn.addEventListener('click', function () {
            if (pickedLat === null || pickedLng === null) {
                if (mapStatusEl) mapStatusEl.textContent =
                    'Please click the map to place a pin first.';
                return;
            }
            setCoords(pickedLat, pickedLng);
            closeModal();
        });
    }

    // Close modal
    var closeBtn = document.getElementById('map-close-btn');
    if (closeBtn) closeBtn.addEventListener('click', closeModal);
    if (mapModal) mapModal.addEventListener('click', function (e) {
        if (e.target === mapModal) closeModal();
    });

    function closeModal() {
        if (mapModal) mapModal.style.display = 'none';
    }

    // Nominatim search
    function doSearch() {
        if (!mapSearchIn) return;
        var q = mapSearchIn.value.trim();
        if (!q) return;
        if (mapSearchBtn) { mapSearchBtn.disabled = true; mapSearchBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span>'; }
        if (mapStatusEl) mapStatusEl.textContent = 'Searching\u2026';

        fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&q=' +
              encodeURIComponent(q), { headers: { 'Accept-Language': 'en' } })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (mapSearchBtn) { mapSearchBtn.disabled = false; mapSearchBtn.innerHTML = '<i class="bi bi-search"></i>'; }
                if (!data.length) {
                    if (mapStatusEl) mapStatusEl.textContent = 'No results found. Try a different search.';
                    return;
                }
                var lat = parseFloat(data[0].lat);
                var lng = parseFloat(data[0].lon);
                leafletMap.setView([lat, lng], 14);
                placeMarker(lat, lng);
                if (mapStatusEl) mapStatusEl.textContent = 'Found: ' + data[0].display_name;
            })
            .catch(function () {
                if (mapSearchBtn) { mapSearchBtn.disabled = false; mapSearchBtn.innerHTML = '<i class="bi bi-search"></i>'; }
                if (mapStatusEl) mapStatusEl.textContent = 'Search failed. Check your connection.';
            });
    }

    if (mapSearchBtn) mapSearchBtn.addEventListener('click', doSearch);
    if (mapSearchIn)  mapSearchIn.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); doSearch(); }
    });

    // ── Form submit guard ─────────────────────────────────────
    // Only hard-block if the form has data-require-location="true"
    // (set on upload page). Edit page uses server-side fallback.
    var form = document.querySelector('form[enctype="multipart/form-data"]');
    if (form && form.dataset.requireLocation === 'true') {
        form.addEventListener('submit', function (e) {
            if (!latInput.value || !lngInput.value) {
                e.preventDefault();
                if (statusEl) {
                    statusEl.innerHTML =
                        '<span class="text-danger fw-semibold">' +
                        '&#9888; Location required. Use &ldquo;Get My Location&rdquo; or &ldquo;Choose on Map&rdquo;.' +
                        '</span>';
                }
                var scrollTo = gpsBtn || mapBtn;
                if (scrollTo) scrollTo.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }
        });
    }
})();
