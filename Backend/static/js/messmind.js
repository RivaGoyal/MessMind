/*
 * MessMind shared browser script
 *  - adds the CSRF token to every POST form and every same-origin fetch POST
 *  - keeps the notification bell up to date
 */
(function () {
    "use strict";

    const meta = document.querySelector('meta[name="csrf-token"]');
    const token = meta ? meta.getAttribute("content") : "";

    function protectForms(root) {
        (root || document).querySelectorAll("form").forEach(function (form) {
            const method = (form.getAttribute("method") || "GET").toUpperCase();
            if (method !== "POST" || form.querySelector('input[name="csrf_token"]')) {
                return;
            }
            const input = document.createElement("input");
            input.type = "hidden";
            input.name = "csrf_token";
            input.value = token;
            form.appendChild(input);
        });
    }

    // Forms present now and forms added later (for example inside modals)
    protectForms(document);
    new MutationObserver(function () { protectForms(document); })
        .observe(document.documentElement, { childList: true, subtree: true });

    // Same-origin fetch requests that change data carry the token in a header
    const originalFetch = window.fetch;
    window.fetch = function (resource, options) {
        options = options || {};
        const method = (options.method || "GET").toUpperCase();
        const url = typeof resource === "string" ? resource : resource.url;
        const sameOrigin = !/^https?:\/\//i.test(url) || url.indexOf(window.location.origin) === 0;
        if (method !== "GET" && sameOrigin) {
            options.headers = new Headers(options.headers || {});
            options.headers.set("X-CSRFToken", token);
        }
        return originalFetch.call(this, resource, options);
    };

    // Notification bell (refreshes every 60 seconds)
    const badge = document.getElementById("bellBadge");
    const feedUrl = document.body.getAttribute("data-feed-url");
    if (badge && feedUrl) {
        const refresh = function () {
            originalFetch(feedUrl, { credentials: "same-origin" })
                .then(function (r) { return r.ok ? r.json() : { unread: 0 }; })
                .then(function (data) {
                    if (data.unread > 0) {
                        badge.textContent = data.unread > 99 ? "99+" : data.unread;
                        badge.classList.remove("d-none");
                    } else {
                        badge.classList.add("d-none");
                    }
                    document.querySelectorAll("[data-unread-count]").forEach(function (el) {
                        el.textContent = data.unread;
                        el.classList.toggle("d-none", !data.unread);
                    });
                })
                .catch(function () {});
        };
        refresh();
        setInterval(refresh, 60000);
    }
    // ---------- Phone layout: slide-out sidebar and scrollable tables ----------
    (function () {
        const toggle = document.getElementById("menuToggle");
        const backdrop = document.getElementById("sidebarBackdrop");
        const sidebar = document.getElementById("appSidebar");
        if (toggle && sidebar) {
            const setOpen = function (open) {
                document.body.classList.toggle("sidebar-open", open);
                toggle.setAttribute("aria-expanded", open ? "true" : "false");
            };
            toggle.addEventListener("click", function () {
                setOpen(!document.body.classList.contains("sidebar-open"));
            });
            if (backdrop) {
                backdrop.addEventListener("click", function () { setOpen(false); });
            }
            document.addEventListener("keydown", function (event) {
                if (event.key === "Escape") { setOpen(false); }
            });
            window.addEventListener("resize", function () {
                if (window.innerWidth >= 992) { setOpen(false); }
            });
        }

        // Wide tables scroll sideways on small screens instead of breaking the page.
        document.querySelectorAll("table").forEach(function (table) {
            const parent = table.parentElement;
            if (!parent || parent.classList.contains("table-responsive") ||
                    getComputedStyle(parent).overflowX === "auto") {
                return;
            }
            const wrap = document.createElement("div");
            wrap.className = "table-responsive";
            parent.insertBefore(wrap, table);
            wrap.appendChild(table);
        });
    })();

})();
