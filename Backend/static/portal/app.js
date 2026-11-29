/* MessMind customer app - shared behaviour (toasts, app bar, install, service worker) */
(function () {
    "use strict";

    // Toasts disappear by themselves
    document.querySelectorAll(".pm-toast").forEach(function (toast, index) {
        setTimeout(function () {
            toast.classList.add("hide");
            setTimeout(function () { toast.remove(); }, 400);
        }, 4200 + index * 600);
        toast.addEventListener("click", function () { toast.remove(); });
    });

    // App bar gets a border once the page is scrolled
    var bar = document.querySelector(".pm-appbar");
    if (bar) {
        var onScroll = function () { bar.classList.toggle("scrolled", window.scrollY > 4); };
        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();
    }

    // Disable submit buttons after the first tap (no double orders / payments)
    document.querySelectorAll("form[data-once]").forEach(function (form) {
        form.addEventListener("submit", function () {
            form.querySelectorAll("button[type=submit], button:not([type])").forEach(function (b) {
                setTimeout(function () { b.disabled = true; }, 0);
            });
        });
    });

    // ----- Install as an app (Android / Chrome / Edge) -----
    var deferredPrompt = null;
    window.addEventListener("beforeinstallprompt", function (event) {
        event.preventDefault();
        deferredPrompt = event;
        document.querySelectorAll(".pm-install").forEach(function (el) { el.classList.add("show"); });
    });
    document.querySelectorAll("[data-install]").forEach(function (button) {
        button.addEventListener("click", function () {
            if (deferredPrompt) {
                deferredPrompt.prompt();
                deferredPrompt.userChoice.finally(function () { deferredPrompt = null; });
                document.querySelectorAll(".pm-install").forEach(function (el) { el.classList.remove("show"); });
            }
        });
    });
    // iPhone: show the "Share > Add to Home Screen" tip instead
    var isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
    var standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone;
    if (isIOS && !standalone) {
        document.querySelectorAll(".pm-install-ios").forEach(function (el) { el.classList.add("show"); });
    }

    if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" ||
                                         location.hostname === "127.0.0.1")) {
        navigator.serviceWorker.register("/sw.js").catch(function () { /* optional */ });
    }

    // Small helper used by pages
    window.MM = {
        rupees: function (n) {
            n = Number(n || 0);
            return "₹" + (n % 1 === 0 ? n.toLocaleString("en-IN") : n.toLocaleString("en-IN", { minimumFractionDigits: 2 }));
        },
        vibrate: function (ms) { try { if (navigator.vibrate) { navigator.vibrate(ms || 10); } } catch (e) {} }
    };
})();
