// Older Home Screen apps need a visible notification for every Web Push.
// Never read, intercept or cache requests for the dashboard or a report.
"use strict";

function isReport(url) {
  const prefix = self.location.origin + "/#morning=";
  if (typeof url !== "string" || !url.startsWith(prefix)) return false;
  const date = url.slice(prefix.length);
  return /^\d{4}-\d{2}-\d{2}$/.test(date) && !date.startsWith("0000") &&
    Number.isFinite(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date;
}

self.addEventListener("push", event => {
  if (event.notification) return; // The browser can display the declarative notice.
  let payload;
  try { payload = event.data?.json(); } catch { return; }
  const url = payload?.notification?.navigate;
  if (payload?.web_push !== 8030 || !isReport(url)) return;
  event.waitUntil(self.registration.showNotification("AmbientGuardian", {
    body: "Your morning report is ready. Tap to read it.",
    data: url
  }));
});

self.addEventListener("notificationclick", event => {
  const url = event.notification.data;
  if (!isReport(url)) return;
  event.notification.close();
  event.waitUntil(self.clients.openWindow(url));
});
