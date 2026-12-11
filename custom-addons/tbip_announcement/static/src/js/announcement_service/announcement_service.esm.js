/* Copyright 2024 Tecnativa - David Vidal
 * Copyright 2024 Tecnativa - Carlos Roca
 * License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl). */
import {reactive} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {session} from "@web/session";

export const announcementService = {
    dependencies: ["orm", "bus_service"],
    async start(env, {orm, bus_service}) {
        const announcements = reactive({data: [], count: 0});

        // Track ids we already removed locally so we ignore our own bus echo.
        const locallyMarked = new Set();

        const applyResult = (result) => {
            announcements.data = result.data;
            announcements.count = result.count;
        };

        const refresh = async () => {
            const result = await orm.call("res.users", "get_announcements", [], {
                context: session.user_context,
            });
            applyResult(result);
        };

        const removeLocally = (announcementId) => {
            const before = announcements.data.length;
            announcements.data = announcements.data.filter(
                (a) => a.id !== announcementId
            );
            if (announcements.data.length !== before) {
                announcements.count = announcements.data.length;
            }
        };

        const markAsRead = async (announcementId) => {
            // Optimistic local update — the active tab feels instant.
            locallyMarked.add(announcementId);
            removeLocally(announcementId);
            try {
                await orm.call(
                    "res.users",
                    "mark_announcement_as_read",
                    [announcementId],
                    {context: session.user_context}
                );
            } catch (e) {
                // Roll back on failure so the user sees the announcement again.
                locallyMarked.delete(announcementId);
                await refresh();
                throw e;
            }
        };

        // Seed from session if available, otherwise fetch once
        if (session.announcements) {
            applyResult(session.announcements);
        } else {
            await refresh();
        }

        // Server pushed: a new announcement was created/edited/unlinked.
        bus_service.subscribe("tbip_announcement/refresh", async () => {
            await refresh();
        });

        // Server pushed: this user marked something as read (possibly in another tab).
        bus_service.subscribe("tbip_announcement/read", ({announcement_id}) => {
            if (locallyMarked.has(announcement_id)) {
                // This is the echo of our own action — already handled.
                locallyMarked.delete(announcement_id);
                return;
            }
            removeLocally(announcement_id);
        });

        bus_service.start();

        return {announcements, refresh, markAsRead};
    },
};

registry.category("services").add("announcementService", announcementService);