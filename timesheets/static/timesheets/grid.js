// Live week total for the timesheet grid.
//
// Mirrors timesheets/durations.py closely enough to give feedback while
// typing. The server parses and validates every value again on save.
(function () {
  "use strict";

  const MINUTES_PER_UNIT = { d: 8 * 60, h: 60, m: 1 };
  const MAX_MINUTES_PER_DAY = 24 * 60;
  const NUMBER = "(?:\\d+(?:\\.\\d+)?|\\.\\d+)";
  const PART = new RegExp("(" + NUMBER + ")\\s*([dhm])", "gi");
  const WHOLE = new RegExp("^\\s*(?:" + NUMBER + "\\s*[dhm]\\s*)+$", "i");
  const INVALID_CLASS = "is-invalid";

  // Return whole minutes, null for a blank value, or NaN for an invalid one.
  function parseDuration(text) {
    if (text.trim() === "") return null;
    if (!WHOLE.test(text)) return NaN;
    const seenUnits = new Set();
    let minutes = 0;
    for (const match of text.matchAll(PART)) {
      const unit = match[2].toLowerCase();
      if (seenUnits.has(unit)) return NaN;
      seenUnits.add(unit);
      minutes += Number(match[1]) * MINUTES_PER_UNIT[unit];
    }
    const rounded = Math.round(minutes);
    if (Math.abs(minutes - rounded) > 1e-9) return NaN;
    if (rounded <= 0 || rounded > MAX_MINUTES_PER_DAY) return NaN;
    return rounded;
  }

  function formatDuration(minutes) {
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    const parts = [];
    if (hours) parts.push(hours + "h");
    if (rest || parts.length === 0) parts.push(rest + "m");
    return parts.join(" ");
  }

  function updateTotal(inputs, output) {
    let total = 0;
    for (const input of inputs) {
      const minutes = parseDuration(input.value);
      const isInvalid = Number.isNaN(minutes);
      // Leave server-side errors in place until the value changes.
      if (input.dataset.touched) input.classList.toggle(INVALID_CLASS, isInvalid);
      if (minutes && !isInvalid) total += minutes;
    }
    output.textContent = formatDuration(total);
  }

  document.addEventListener("DOMContentLoaded", function () {
    const output = document.getElementById("week-total");
    const inputs = document.querySelectorAll("input[data-duration]");
    if (!output || inputs.length === 0) return;
    for (const input of inputs) {
      input.addEventListener("input", function () {
        input.dataset.touched = "true";
        updateTotal(inputs, output);
      });
    }
    updateTotal(inputs, output);
  });
})();
