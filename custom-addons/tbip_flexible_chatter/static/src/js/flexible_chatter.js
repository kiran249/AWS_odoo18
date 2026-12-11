/**
 * Flexible Chatter – resizable chatter panel for Odoo 18
 * Targets the actual Odoo 18 layout where chatter is a flex sibling
 * of the form sheet inside .o_form_renderer or .o_content
 */
(function () {
    "use strict";

    var STORAGE_KEY = "flexible_chatter.width";
    var MIN_WIDTH_PX = 200;
    var MAX_WIDTH_FRAC = 0.75;

    function getSavedWidth() {
        try { var v = localStorage.getItem(STORAGE_KEY); return v ? parseInt(v, 10) : null; }
        catch (e) { return null; }
    }

    function saveWidth(px) {
        try { localStorage.setItem(STORAGE_KEY, String(Math.round(px))); }
        catch (e) {}
    }

    // Find the chatter element – try multiple known selectors
    function findChatter(root) {
        return root.querySelector(".o-mail-ChatterContainer") ||
               root.querySelector(".o_FormRenderer_chatterContainer") ||
               root.querySelector("[class*='ChatterContainer']");
    }

    function setupChatter(chatterEl) {
        if (chatterEl.dataset.flexibleChatter) return;

        // The chatter must have a parent we can measure
        var parent = chatterEl.parentElement;
        if (!parent) return;

        chatterEl.dataset.flexibleChatter = "1";

        // Make sure the chatter and its parent are flex-ready
        // Odoo 18 already does this for the form+chatter row, but be safe
        var parentStyle = window.getComputedStyle(parent);
        if (parentStyle.display !== "flex" && parentStyle.display !== "inline-flex") {
            parent.style.display = "flex";
            parent.style.alignItems = "stretch";
        }

        // Lock chatter to its current rendered width so flex doesn't collapse it
        var initialWidth = chatterEl.offsetWidth || 400;
        var saved = getSavedWidth();
        var startingWidth = saved || initialWidth;

        chatterEl.style.flex = "0 0 " + startingWidth + "px";
        chatterEl.style.width = startingWidth + "px";
        chatterEl.style.minWidth = MIN_WIDTH_PX + "px";
        chatterEl.style.maxWidth = (parent.offsetWidth * MAX_WIDTH_FRAC) + "px";
        chatterEl.style.overflowY = "auto";
        chatterEl.style.position = "relative";

        // --- Drag handle ---
        var handle = document.createElement("div");
        handle.className = "o_chatter_resize_handle";
        handle.title = "Drag to resize · Double-click to reset";

        var tooltip = document.createElement("span");
        tooltip.className = "o_resize_tooltip";
        handle.appendChild(tooltip);

        // --- Collapse button ---
        var collapseBtn = document.createElement("button");
        collapseBtn.className = "o_chatter_collapse_btn";
        collapseBtn.title = "Collapse chatter";
        collapseBtn.innerHTML = "&#x276E;";

        chatterEl.prepend(collapseBtn);
        chatterEl.prepend(handle);

        // --- Collapse ---
        var collapsed = false;
        var widthBeforeCollapse = startingWidth;

        collapseBtn.addEventListener("click", function () {
            collapsed = !collapsed;
            if (collapsed) {
                widthBeforeCollapse = chatterEl.offsetWidth;
                chatterEl.style.flex = "0 0 32px";
                chatterEl.style.width = "32px";
                chatterEl.style.overflow = "hidden";
                collapseBtn.innerHTML = "&#x276F;";
                collapseBtn.title = "Expand chatter";
            } else {
                chatterEl.style.flex = "0 0 " + widthBeforeCollapse + "px";
                chatterEl.style.width = widthBeforeCollapse + "px";
                chatterEl.style.overflow = "";
                collapseBtn.innerHTML = "&#x276E;";
                collapseBtn.title = "Collapse chatter";
            }
        });

        // --- Mouse drag ---
        var dragStartX = 0;
        var dragStartWidth = 0;

        handle.addEventListener("mousedown", function (e) {
            if (collapsed) return;
            e.preventDefault();
            dragStartX = e.clientX;
            dragStartWidth = chatterEl.offsetWidth;
            handle.classList.add("o_dragging");
            document.body.classList.add("o_chatter_resizing");

            function onMove(ev) {
                var maxW = parent.offsetWidth * MAX_WIDTH_FRAC;
                // dragging left (negative delta) = making chatter wider
                var delta = dragStartX - ev.clientX;
                var newW = Math.min(maxW, Math.max(MIN_WIDTH_PX, dragStartWidth + delta));
                chatterEl.style.flex = "0 0 " + newW + "px";
                chatterEl.style.width = newW + "px";
                tooltip.textContent = Math.round(newW) + " px";
            }

            function onUp() {
                handle.classList.remove("o_dragging");
                document.body.classList.remove("o_chatter_resizing");
                saveWidth(chatterEl.offsetWidth);
                document.removeEventListener("mousemove", onMove);
                document.removeEventListener("mouseup", onUp);
            }

            document.addEventListener("mousemove", onMove);
            document.addEventListener("mouseup", onUp);
        });

        // Double-click to reset
        handle.addEventListener("dblclick", function () {
            localStorage.removeItem(STORAGE_KEY);
            chatterEl.style.flex = "0 0 " + initialWidth + "px";
            chatterEl.style.width = initialWidth + "px";
            tooltip.textContent = "Reset!";
            setTimeout(function () { tooltip.textContent = ""; }, 900);
        });
    }

    function scanAndSetup(root) {
        if (!root || !root.querySelectorAll) return;

        // Try inside known form wrappers first
        var selectors = [
            ".o_form_renderer",
            ".o_form_view",
            ".o_content",
            ".o_action_manager"
        ];

        var found = false;
        for (var s = 0; s < selectors.length; s++) {
            var containers = root.querySelectorAll(selectors[s]);
            for (var c = 0; c < containers.length; c++) {
                var chatter = findChatter(containers[c]);
                if (chatter) {
                    setupChatter(chatter);
                    found = true;
                }
            }
        }

        // Fallback: scan the whole root
        if (!found) {
            var chatter = findChatter(root);
            if (chatter) setupChatter(chatter);
        }
    }

    var observer = new MutationObserver(function (mutations) {
        for (var m = 0; m < mutations.length; m++) {
            var nodes = mutations[m].addedNodes;
            for (var n = 0; n < nodes.length; n++) {
                if (nodes[n].nodeType === 1) {
                    // Only act if it's a substantial DOM addition (form view navigation)
                    scanAndSetup(nodes[n]);
                }
            }
        }
    });

    function init() {
        observer.observe(document.body, { childList: true, subtree: true });
        scanAndSetup(document.body);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
