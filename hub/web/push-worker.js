// Older Home Screen apps need a visible notification for every Web Push.
// Never read, intercept or cache requests for the dashboard or a report.
"use strict";

// An older worker accepts dated links only. Use this handler for the next
// push even if a Home Screen window is still open during the update.
self.addEventListener("install", event => event.waitUntil(self.skipWaiting()));

const overview = self.location.origin + "/#overview";

function isReport(url) {
  const prefix = self.location.origin + "/#morning=";
  if (typeof url !== "string" || !url.startsWith(prefix)) return false;
  const date = url.slice(prefix.length);
  return /^\d{4}-\d{2}-\d{2}$/.test(date) && !date.startsWith("0000") &&
    Number.isFinite(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date;
}

function cameraBody(notification) {
  if (notification?.navigate !== overview || notification.title !== "AmbientGuardian" ||
      typeof notification.body !== "string") return null;
  const body = notification.body;
  for (const ending of [" hasn't sent an update for 10 minutes. Tap to check.",
                        " is sending updates again. Tap to check."]) {
    if (body === "A camera" + ending) return body;
    if (!body.startsWith("The ") || !body.endsWith(" camera" + ending)) continue;
    const room = body.slice(4, -(" camera" + ending).length);
    if (room === room.trim() && /^[\p{L}\p{N}][\p{L}\p{M}\p{N} '’()&-]{0,63}$/u.test(room)) return body;
  }
  return null;
}

self.addEventListener("push", event => {
  if (event.notification) return; // The browser can display the declarative notice.
  let payload;
  try { payload = event.data?.json(); } catch { return; }
  const url = payload?.notification?.navigate;
  if (payload?.web_push !== 8030) return;
  const body = isReport(url) ? "Your morning report is ready. Tap to read it." : cameraBody(payload.notification);
  if (body) event.waitUntil(self.registration.showNotification("AmbientGuardian", {body, data: url}));
});

self.addEventListener("notificationclick", event => {
  const url = event.notification.data;
  if (!isReport(url) && url !== overview) return;
  event.notification.close();
  event.waitUntil(self.clients.openWindow(url));
});
