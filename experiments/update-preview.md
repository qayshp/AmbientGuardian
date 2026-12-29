# Review a hub update without touching a hub

Open [the standalone preview](update-preview.html) locally in a modern browser. It has no backend. Every status, version, time and source is invented. Closing or reloading the page discards the rehearsal. This is the design exercise in [#38](https://github.com/qayshp/AmbientGuardian/issues/38), separate from the [proposed update process](../docs/deployment-proposal.md#updates-after-a-merge).

## Try it

- **Rollback** starts with all three sources back. The second line tells you what failed earlier. Open **Show activity** to see the order. **Review update** lets you recheck the offer. Approval is still required.
- In **Approval**, try pausing and resuming. Approve the example and choose a source failure, then repeat with passing checks. The last healthy version should change only when checks pass. Reset returns to the selected starting example.
- Compare **Source gap**, **Offline** and **Delayed**. These distinguish an existing missing source, no update connection and a report still being saved. None says the new software failed.
- **Stopped** and **Failed return** have no retry. The latter requires local inspection. A working version does not prove that someone is visible in the dark.

### Reproduce

For an optional logic check install Node 22 or 24 and `jsdom@26.1.0` into a disposable directory outside this checkout with `npm install --prefix <directory> --ignore-scripts jsdom@26.1.0`. Point `NODE_PATH` to its `node_modules` directory. Run `node tests/browser/update-preview.cjs` from the checkout. The [component test](../tests/browser/update-preview.cjs) fakes only the open state of a dialog. It checks ten examples, transitions, reset, bounded history and the absence of external references. It cannot check layout, focus or actual network traffic.

For the [browser check](../tests/browser/update-preview-browser.cjs) use the [optional browser test environment](../hub/README.md#last-7-nights) with Chrome, WebKit and Node.js able to resolve `playwright`. Run `node tests/browser/update-preview-browser.cjs`. It serves the page from memory in fresh offline browser contexts. It checks navigation, focus, layout and the network and storage boundaries across all ten examples.

**2026-12-26 UTC · base `362e80b` plus this preview.** The component test passed on Node 24.18.0 and static CSS parsing succeeded. Browser behavior was untested at that point.

**2026-12-29 UTC · base `ce7795d` plus the browser changes.** With double text at 320 CSS pixels, the header overflowed and the offline version value ran off the page. Tab could leave the modal actions. The preview now wraps the header, stacks controls and versions when space is tight and cycles focus among the visible dialog buttons. Escape returns to the initiating button.

Chrome and WebKit passed at 320, 390 and 1280 CSS pixels at normal and double text size. The checks used Tab in both directions, arrows, Enter, Escape, and visible keyboard focus. Only the intercepted document was requested. No cookies, web storage, IndexedDB or cache entries remained. The component checks passed too. This was a desktop rehearsal with enlarged text. Confirm physical phone interaction and native browser zoom before connecting any real controls. The preview has no connection to the pilot.

## What must precede a real control

Keep update authority separate from read-only caregiver access. Independently authenticate the owner and protect each mutation against cross-site requests and stale or replayed approvals. Bind approval to one verified release and host. Check the current local policy, time window, Stop, archive compatibility, report state and source freshness again immediately before switching. A rollback blocks automatic retry. Require an explicit decision after investigation. Never expose credentials, camera actions or a remote shell in this view. The sample hours and three-source baseline are illustrative.
