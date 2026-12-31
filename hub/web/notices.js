"use strict";

(() => {
  if (!document.documentElement.hasAttribute("data-tailnet-viewer")) return;
  const byId = id => document.getElementById(id);
  const overnight = byId("overnight"), panel = byId("morning-notices");
  const enable = byId("notice-enable"), disable = byId("notice-disable"), retry = byId("notice-retry");
  const standalone = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  let manager, key, subscription, choices, busy = false;
  const camera = document.createElement("section");
  const heading = document.createElement("h3"), details = document.createElement("p");
  const cameraStatus = document.createElement("p"), toggle = document.createElement("button");
  heading.textContent = "Camera alerts";
  details.className = "sub";
  cameraStatus.setAttribute("role", "status");
  cameraStatus.id = "camera-notice-status";
  toggle.type = "button";
  toggle.id = "camera-notice-toggle";
  camera.hidden = true;
  camera.append(heading, details, cameraStatus, toggle);
  panel.append(camera);

  // A phone may only open the overview. Refresh an existing fallback handler
  // there too, without creating a subscription or prompting for permission.
  if (standalone && navigator.serviceWorker?.getRegistration) {
    navigator.serviceWorker.getRegistration().then(registration => {
      if (registration?.active?.scriptURL === location.origin + "/push-worker.js") return registration.update();
    }).catch(() => {}); // Registration is checked again when managing reminders.
  }

  async function fingerprint(endpoint) {
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(endpoint));
    return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
  }

  function show(message, {turnOn = false, turnOff = false, check = false} = {}) {
    choices = null;
    camera.hidden = true;
    disable.textContent = "Turn off";
    enable.textContent = "Turn on notifications";
    byId("notice-status").textContent = message;
    enable.hidden = !turnOn;
    disable.hidden = !turnOff;
    retry.hidden = !check;
    panel.hidden = false;
  }

  function enrolled(state) {
    const morning = state.morning ?? true;
    const warning = !morning ? "" : ["unknown", "rejected"].includes(state.last_result)
      ? " The last send on " + state.last_attempt + " could not be confirmed. You can still read saved reports here."
      : state.check_failed ? " MediaPC couldn’t check for a report. Check again shortly." : "";
    if (!state.camera_eligible || !state.subscription_id) {
      show(morning ? "Notifications are on." + warning : "No alerts are enabled. Turn off to remove this setup.",
        {turnOff: true, check: !!warning});
      return;
    }
    show((morning ? "Morning reminders are on." : "Morning reminders are off.") + warning,
      {turnOn: !morning, turnOff: morning, check: !!warning || state.camera_check_failed});
    disable.textContent = "Turn off morning reminders";
    enable.textContent = "Turn on morning reminders";
    choices = {id: state.subscription_id, camera: state.camera};
    details.textContent = "Day or night, get an alert after 10 minutes without updates and another after two minutes of steady updates. " +
      (state.camera_named ? "Room names can appear on your Lock Screen and paired watch." :
        "Alerts can appear on your Lock Screen and paired watch without room names.");
    cameraStatus.textContent = (state.camera ? "Camera alerts are on." : "Camera alerts are off.") +
      (state.camera_check_failed ? " MediaPC couldn’t verify camera alerts. Check again shortly." : "");
    toggle.textContent = state.camera ? "Turn off camera alerts" : "Turn on camera alerts";
    camera.hidden = false;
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
    camera.hidden = true;
    choices = null;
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
        show("To allow reminders, open Settings → Notifications → AmbientGuardian on this phone.",
          {turnOff: state.active && !state.camera, check: true});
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
        show("This web app needs iOS 16.4 or later for notifications.", {turnOff: state.active && !state.camera});
        return;
      }
      key = Uint8Array.from(atob(state.public_key.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0));
      subscription = await manager.getSubscription();
      const previous = subscription?.options?.applicationServerKey;
      const matches = subscription && (!state.subscription_id || state.subscription_id === await fingerprint(subscription.endpoint));
      const changed = previous && String(new Uint8Array(previous)) !== String(key);
      if (state.camera && (!matches || window.Notification?.permission !== "granted" || changed)) {
        show("Another setup has camera alerts. Manage them from the enrolled Home Screen app.", {check: true});
      } else if (changed) {
        show("The notification key changed. Turn off the previous setup, then turn notifications on again.", {turnOff: true});
      } else if (state.active && matches && window.Notification?.permission === "granted") {
        enrolled(state);
      } else {
        show(state.active ? "Another setup is active. Turn on notifications here to replace it." : "Notifications are off.",
          {turnOn: true, turnOff: state.active});
      }
    } catch {
      show("Couldn’t check notifications. Check Tailscale and try again.", {check: true});
    } finally {
      busy = false;
    }
  }

  async function change(turnOn, category = "morning") {
    if (busy) return;
    const selection = choices;
    if (!selection && category === "camera") return;
    busy = true;
    show(selection ? "Updating notification settings…" : turnOn ? "Connecting this phone…" : "Turning notifications off…");
    try {
      if (turnOn && !selection) {
        subscription = await manager.subscribe({userVisibleOnly: true, applicationServerKey: key});
      }
      const state = await status(selection ? {[category]: turnOn, subscription_id: selection.id} :
        {subscription: turnOn ? subscription.toJSON() : null});
      if (!state) return;
      const nowOn = selection && state.active ? state[category] : state.active;
      if (nowOn !== turnOn) throw new Error();
      if (state.active) {
        if (state.subscription_id && state.subscription_id !== await fingerprint(subscription.endpoint)) throw new Error();
        enrolled(state);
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
    if (!subscription) await prepare();
  }

  enable.addEventListener("click", () => change(true));
  disable.addEventListener("click", () => change(false));
  toggle.addEventListener("click", () => change(!choices?.camera, "camera"));
  retry.addEventListener("click", prepare);
  new MutationObserver(prepare).observe(overnight, {attributes: true, attributeFilter: ["hidden"]});
  document.addEventListener("visibilitychange", prepare);
  prepare();
})();
