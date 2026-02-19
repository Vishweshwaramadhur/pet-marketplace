/* ============================================================
   Pet Marketplace – main.js
   Client-side helpers:
     • Image preview before upload
     • Pincode mode toggle (exact vs range)
     • Price range toggle
     • Auto-dismiss flash messages
     • Delete confirmation dialogs
     • Expiry countdown display
   ============================================================ */

document.addEventListener('DOMContentLoaded', function () {

    // ─── Auto-dismiss flash messages after 4 s ────────────────
    document.querySelectorAll('.alert.auto-dismiss').forEach(function (el) {
        setTimeout(function () {
            var bsAlert = bootstrap.Alert.getOrCreateInstance(el);
            bsAlert.close();
        }, 4000);
    });

    // ─── Image Preview (upload / edit forms) ──────────────────
    var imgInput    = document.getElementById('images');
    var previewBox  = document.getElementById('image-preview-container');
    var imgCountMsg = document.getElementById('img-count-msg');
    var MAX_IMGS    = 5;

    if (imgInput && previewBox) {
        imgInput.addEventListener('change', function () {
            previewBox.innerHTML = '';
            var files = Array.from(this.files).slice(0, MAX_IMGS);

            if (imgCountMsg) {
                imgCountMsg.textContent =
                    files.length + ' image(s) selected (max ' + MAX_IMGS + ')';
            }

            files.forEach(function (file) {
                if (!file.type.match(/image\/(jpeg|jpg|png)/i)) return;
                var reader = new FileReader();
                reader.onload = function (e) {
                    var img = document.createElement('img');
                    img.src = e.target.result;
                    img.className = 'preview-thumb';
                    img.title = file.name;
                    previewBox.appendChild(img);
                };
                reader.readAsDataURL(file);
            });
        });
    }

    // ─── Advanced Filters Toggle ──────────────────────────────
    var toggleFilters = document.getElementById('toggle-filters');
    var advFilters    = document.getElementById('advanced-filters');

    if (toggleFilters && advFilters) {
        // Restore open state if any advanced filter has a value
        var hasAdvanced = ['pet_type', 'gender', 'adoption_type',
                           'price_min', 'price_max']
            .some(function (n) {
                var el = document.getElementById('f-' + n);
                return el && el.value;
            });

        if (hasAdvanced) {
            advFilters.classList.add('show');
            toggleFilters.setAttribute('aria-expanded', 'true');
        }

        toggleFilters.addEventListener('click', function () {
            advFilters.classList.toggle('show');
        });
    }

    // ─── Confirm Delete ───────────────────────────────────────
    document.querySelectorAll('[data-confirm]').forEach(function (el) {
        el.addEventListener('click', function (e) {
            var msg = this.dataset.confirm || 'Are you sure?';
            if (!confirm(msg)) {
                e.preventDefault();
            }
        });
    });

    // ─── Delete form submit via button ────────────────────────
    document.querySelectorAll('[data-delete-form]').forEach(function (btn) {
        btn.addEventListener('click', function (e) {
            e.preventDefault();
            var msg = this.dataset.confirm || 'Delete this item?';
            if (!confirm(msg)) return;
            var form = document.getElementById(this.dataset.deleteForm);
            if (form) form.submit();
        });
    });

    // ─── Expiry Countdown ─────────────────────────────────────
    document.querySelectorAll('[data-created]').forEach(function (el) {
        var created   = new Date(el.dataset.created);
        var expiresAt = new Date(created.getTime() + 20 * 24 * 60 * 60 * 1000);
        var now       = new Date();
        var diffMs    = expiresAt - now;

        if (diffMs <= 0) {
            el.textContent = 'Expired';
            return;
        }

        var diffDays = Math.ceil(diffMs / (1000 * 60 * 60 * 24));
        var label    = diffDays === 1 ? '1 day left' : diffDays + ' days left';
        el.textContent = label;

        // Colour code urgency
        if (diffDays <= 3) el.className += ' text-danger fw-bold';
        else if (diffDays <= 7) el.className += ' text-warning fw-bold';
        else el.className += ' text-success';
    });

    // ─── WhatsApp number formatter ────────────────────────────
    // Strips leading zeros/spaces and prefixes +91 for Indian numbers
    document.querySelectorAll('.wa-link').forEach(function (link) {
        var raw = link.dataset.wa || '';
        var clean = raw.replace(/\D/g, '');
        if (clean.length === 10) clean = '91' + clean;
        link.href = 'https://wa.me/' + clean;
    });

    // ─── Character counter for description ───────────────────
    var descTa = document.getElementById('description');
    var charCt = document.getElementById('desc-char-count');
    if (descTa && charCt) {
        function updateCount() {
            charCt.textContent = descTa.value.length + ' / 1000';
        }
        descTa.addEventListener('input', updateCount);
        updateCount();
    }

    // ─── Price field – disable if Free Adoption ───────────────
    var adoptionSel = document.getElementById('adoption_type');
    var priceInput  = document.getElementById('price');
    var negCheck    = document.getElementById('negotiable');

    if (adoptionSel && priceInput) {
        function handleAdoptionChange() {
            var isFree = adoptionSel.value === 'Free Adoption';
            priceInput.disabled = isFree;
            if (isFree) { priceInput.value = '0'; }
            if (negCheck) negCheck.disabled = isFree;
        }
        adoptionSel.addEventListener('change', handleAdoptionChange);
        handleAdoptionChange();   // run on load (edit page)
    }

    // ─── Tooltip init (Bootstrap 5) ───────────────────────────
    var tooltipEls = document.querySelectorAll('[data-bs-toggle="tooltip"]');
    tooltipEls.forEach(function (el) {
        new bootstrap.Tooltip(el);
    });

    // ─── Chat Box ─────────────────────────────────────────────
    var chatWrapper = document.getElementById('chat-wrapper');
    if (chatWrapper) {
        var petId    = chatWrapper.dataset.petId;
        var sellerId = parseInt(chatWrapper.dataset.sellerId);
        var meId     = parseInt(chatWrapper.dataset.me);
        var isSeller = (meId === sellerId);
        var activeBuyerId = null;
        var pollTimer = null;

        // Toggle collapse
        document.getElementById('chat-toggle').addEventListener('click', function () {
            var body = document.getElementById('chat-body');
            body.style.display = body.style.display === 'none' ? 'block' : 'none';
            this.querySelector('i').className =
                body.style.display === 'none' ? 'bi bi-chevron-up' : 'bi bi-chevron-down';
        });

        function renderMessages(msgs) {
            var box = document.getElementById('chat-messages');
            box.innerHTML = '';
            if (!msgs.length) {
                box.innerHTML = '<div class="text-center text-muted small mt-4">No messages yet. Say hello!</div>';
                return;
            }
            msgs.forEach(function (m) {
                var div = document.createElement('div');
                div.className = 'chat-bubble ' + (m.is_mine ? 'mine' : 'theirs');
                div.innerHTML = '<div>' + m.message.replace(/</g,'&lt;').replace(/>/g,'&gt;') + '</div>'
                              + '<div class="bubble-meta">'
                              + (m.is_mine ? 'You' : m.sender_name) + ' · ' + m.time
                              + '</div>';
                box.appendChild(div);
            });
            box.scrollTop = box.scrollHeight;
        }

        function fetchMessages() {
            var url = '/api/messages/' + petId;
            if (isSeller && activeBuyerId) url += '?buyer_id=' + activeBuyerId;
            if (isSeller && !activeBuyerId) return;
            fetch(url).then(function(r){ return r.json(); }).then(renderMessages);
        }

        function startPolling() {
            if (pollTimer) clearInterval(pollTimer);
            pollTimer = setInterval(fetchMessages, 5000);
            fetchMessages();
        }

        // Buyer: start polling immediately
        if (!isSeller) {
            startPolling();
            var sendBtn = document.getElementById('chat-send');
            var input   = document.getElementById('chat-input');
            function sendBuyerMsg() {
                var txt = input.value.trim();
                if (!txt) return;
                input.value = '';
                fetch('/api/messages/' + petId, {
                    method: 'POST',
                    headers: {'Content-Type':'application/json'},
                    body: JSON.stringify({message: txt})
                }).then(fetchMessages);
            }
            sendBtn.addEventListener('click', sendBuyerMsg);
            input.addEventListener('keydown', function(e){ if(e.key==='Enter') sendBuyerMsg(); });
        }

        // Seller: read buyer_id from URL, load thread and enable reply
        if (isSeller) {
            var urlParams   = new URLSearchParams(window.location.search);
            var buyerFromUrl = urlParams.get('buyer_id');
            var bl          = document.getElementById('buyer-list');
            var replyArea   = document.getElementById('seller-reply-area');

            if (buyerFromUrl) {
                // Buyer selected — show conversation + reply box
                activeBuyerId = parseInt(buyerFromUrl);
                if (bl) bl.style.display = 'none';
                if (replyArea) replyArea.classList.remove('d-none');
                startPolling();
            } else {
                // No buyer selected — prompt seller to go to Messages
                if (bl) bl.innerHTML =
                    '<p class="text-muted small mb-0">' +
                    '<i class="bi bi-info-circle me-1"></i>' +
                    'Go to <a href="/conversations" class="fw-bold">Messages</a> ' +
                    'to view and reply to buyers.' +
                    '</p>';
            }

            // Seller reply handler
            var sellerSend  = document.getElementById('seller-chat-send');
            var sellerInput = document.getElementById('seller-chat-input');
            if (sellerSend && sellerInput) {
                function sendSellerMsg() {
                    var txt = sellerInput.value.trim();
                    if (!txt || !activeBuyerId) return;
                    sellerInput.value = '';
                    fetch('/api/messages/' + petId, {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({message: txt, receiver_id: activeBuyerId})
                    }).then(fetchMessages);
                }
                sellerSend.addEventListener('click', sendSellerMsg);
                sellerInput.addEventListener('keydown', function(e){
                    if (e.key === 'Enter') sendSellerMsg();
                });
            }
        }
    }

    // ─── Unread badge in navbar ───────────────────────────────
    var navBadge = document.getElementById('nav-unread-badge');
    if (navBadge) {
        function updateUnreadBadge() {
            fetch('/unread_count').then(function(r){ return r.json(); }).then(function(d){
                if (d.count > 0) {
                    navBadge.textContent = d.count;
                    navBadge.classList.remove('d-none');
                } else {
                    navBadge.classList.add('d-none');
                }
            }).catch(function(){});
        }
        updateUnreadBadge();
        setInterval(updateUnreadBadge, 15000);
    }

    // ─── Seller Tips Panel (upload form) ─────────────────────
    var petTypeSelect = document.getElementById('pet_type');
    if (petTypeSelect) {
        function showTip(val) {
            ['dog','cat','cow'].forEach(function(t){
                var el = document.getElementById('tip-' + t);
                if (el) el.style.display = (val && val.toLowerCase() === t) ? 'block' : 'none';
            });
        }
        petTypeSelect.addEventListener('change', function(){ showTip(this.value); });
        showTip(petTypeSelect.value); // show on page load (edit form)
    }

});
