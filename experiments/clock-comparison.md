# Which parts of the clock are easiest to read?

Open [Clock comparison](clock-comparison.html) from a local copy in a modern browser. Choose **Fire 7** (1024 × 600 proportions) or **Portal Go** (1280 × 800). Both layouts use the same invented time and date. The enlarged face fits the available space with a visible return button. Escape also returns to the comparison. The samples are static. Close the page to leave the experiment.

## Compare from the normal seat

1. Open one layout and ask for the day, the time and whether it is morning or evening. Note which words are read easily, missed or confused. Switch the order of layouts for the second comparison.
2. Try **Noon**, **Midnight** and **After midnight**. Is the new day clear? Do AM and PM make sense with the period? Try **Long labels** for the narrowest margin.
3. Try both palettes in normal light and dim light without changing device settings. Check glare and legibility separately. Mark each layout **easy**, **effortful** or **unclear** and record only design feedback. Leave the existing clock available throughout.

No default is selected for the app. This preview neither sets the real time nor changes brightness, recovery, camera permission or the existing ICU day periods. Browser proportions cannot establish viewing distance, comfort, Android font behavior or consent for a device trial. See [#40](https://github.com/qayshp/AmbientGuardian/issues/40) and the [orientation requirements](../docs/AmbientGuardian-Product-Handoff.md#2-orientation-clock).

## Reproduce the screen checks

Use a modern browser with container units and native dialogs. Select all six samples in both proportions. Resize between 320 and 1536 CSS pixels, open both designs and return by button and Escape. Check that long text fits, that the weekday advances after midnight, and that switching between three- and four-digit times keeps the rows steady. The time uses tabular figures and reserves room for a four-digit value. Repeat with enlarged text before adapting the design to Android.

**2026-12-26 UTC · base `362e80b` plus this preview.** The browser check found no horizontal text overflow in either layout for the twelve display/sample pairs. Long labels fit at phone, tablet and desktop widths. The enlarged night and day views and keyboard return were exercised. Relative luminance of the specified sRGB colors gives day text contrasts of 19.07 to 1 and 12.70 to 1, and night contrasts of 10.59 to 1 and 10.84 to 1. These calculations exclude hardware brightness and glare. Actual Android text scaling and an observer comparison remain unverified.
