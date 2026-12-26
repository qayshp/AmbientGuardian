"use strict";

(() => {
  if (!document.documentElement.hasAttribute("data-tailnet-viewer")) return;
  const byId = id => document.getElementById(id);
  const overnight = byId("overnight"), panel = byId("morning-notices");
  const enable = byId("notice-enable"), disable = byId("notice-disable"), retry = byId("notice-retry");
  const standalone = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  let manager, key, subscription, busy = false;

  async function fingerprint(endpoint) {
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(endpoint));
    return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
  }

  function show(message, {turnOn = false, turnOff = false, check = false} = {}) {
    byId("notice-status").textContent = message;
    enable.hidden = !turnOn;
    disable.hidden = !turnOff;
    retry.hidden = !check;
    panel.hidden = false;
  }

  async function status(change) {
    const headers = {"X-Guardian-Viewer": "1"};
    if (change) headers["Content-Type"] = "application/json";
    const result = await fetch("/api/notice", {
      method: change ? "POST" : "GET", body: change ? JSON.stringify(change) : undefined,
      headers, mode: "same-origin", credentials: "omit", cache: "no-store", redirect: "error",
      referrerPolicy: "same-origin", signal: AbortSignal.timeout(15000)
    });
    if (result.status === 403 || result.status === 404) {
      panel.hidden = true;
      return null;
    }
    if (!result.ok) throw new Error();
    const value = await result.json();
    if (typeof value.active !== "boolean" || !value.public_key) throw new Error();
    return value;
  }

  async function prepare() {
    if (busy || overnight.hidden || document.hidden) return;
    busy = true;
    panel.hidden = true;
    subscription = null;
    let state;
    try {
      state = await status();
      if (!state) return;
      if (!standalone) {
        show(state.active ? "Notifications are set up. Open AmbientGuardian from the Home Screen to manage them." :
          "In Safari, tap Share → Add to Home Screen. Keep Open as Web App on if shown. Tap Add, then open AmbientGuardian from the Home Screen.");
        return;
      }
      if (window.Notification?.permission === "denied") {
        show("To allow reminders, open Settings → Notifications → AmbientGuardian on this phone.", {turnOff: state.active, check: true});
        return;
      }
      // Prepare before the tap. WebKit requires subscribe() in the click handler.
      manager = window.pushManager;
      if (!manager && navigator.serviceWorker) {
        await navigator.serviceWorker.register("/push-worker.js");
        const ready = await Promise.race([
          navigator.serviceWorker.ready,
          new Promise((_, reject) => setTimeout(reject, 10000))
        ]);
        manager = ready.pushManager;
      }
      if (!manager) {
        show("This web app needs iOS 16.4 or later for notifications.", {turnOff: state.active});
        return;
      }
      key = Uint8Array.from(atob(state.public_key.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0));
      subscription = await manager.getSubscription();
      const previous = subscription?.options?.applicationServerKey;
      if (previous && String(new Uint8Array(previous)) !== String(key)) {
        show("The notification key changed. Turn off the previous setup, then turn notifications on again.", {turnOff: true});
      } else if (state.active && subscription && window.Notification?.permission === "granted" &&
                 (!state.subscription_id || state.subscription_id === await fingerprint(subscription.endpoint))) {
        const warning = ["unknown", "rejected"].includes(state.last_result)
          ? " The last send on " + state.last_attempt + " could not be confirmed. You can still read saved reports here."
          : state.check_failed ? " MediaPC couldn’t check for a report. Check again shortly." : "";
        show("Notifications are on." + warning, {turnOff: true, check: !!warning});
      } else {
        show(state.active ? "Another setup is active. Turn on notifications here to replace it." : "Notifications are off.",
          {turnOn: true, turnOff: state.active});
      }
    } catch {
      show("Couldn’t check notifications. Check Tailscale and try again.", {turnOff: state?.active, check: true});
    } finally {
      busy = false;
    }
  }

  async function change(turnOn) {
    if (busy) return;
    busy = true;
    show(turnOn ? "Connecting this phone…" : "Turning notifications off…");
    try {
      if (turnOn) {
        subscription = await manager.subscribe({userVisibleOnly: true, applicationServerKey: key});
      }
      const state = await status({subscription: turnOn ? subscription.toJSON() : null});
      if (!state) return;
      if (state.active !== turnOn) throw new Error();
      if (turnOn) {
        show("Notifications are on.", {turnOff: true});
      } else {
        // Remove the server destination first so an interrupted unsubscribe stays off.
        try { await subscription?.unsubscribe(); } catch {
          show("Reminders are off at the hub. Check again to refresh this phone.", {check: true});
          return;
        }
        subscription = null;
      }
    } catch {
      show(window.Notification?.permission === "denied"
        ? "Notifications are blocked. Allow AmbientGuardian in iPhone notification settings."
        : "Couldn’t confirm the change. Check your connection and try again.", {check: true});
      return;
    } finally {
      busy = false;
    }
    if (!turnOn) await prepare();
  }

  enable.addEventListener("click", () => change(true));
  disable.addEventListener("click", () => change(false));
  retry.addEventListener("click", prepare);
  new MutationObserver(prepare).observe(overnight, {attributes: true, attributeFilter: ["hidden"]});
  document.addEventListener("visibilitychange", prepare);
  prepare();
})();
