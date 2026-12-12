// The HTML contains the entire decision. Only the visitor's guesses live here.
(() => {
  "use strict";
  const game = document.querySelector("[data-run][data-answer]");
  if (!game) return;

  const {run, answer, contrast, url, daily, latest} = game.dataset;
  const options = [...game.querySelectorAll(".pick")];
  const outcome = game.querySelector("#outcome");
  const reveal = outcome.querySelector("summary");
  const scoreline = game.querySelector(".scoreline");
  const invite = game.querySelector('[data-share="invite"]');
  const copyScore = game.querySelector('[data-share="score"]');
  const shareStatus = game.querySelector(".share-status");
  const shareText = game.querySelector(".share-text");
  const key = "dro.predictions.v1";
  const isSide = value => value === "a" || value === "b";

  // Order is the order of play, including when a visitor plays the archive.
  // A read-only or private browser can still play the current round.
  let rounds = [];
  function localOnly() {
    game.querySelector("#storage-note").textContent =
      "This browser can’t save your score. You can still play on this page.";
  }

  function readRounds() {
    try {
      const data = JSON.parse(localStorage.getItem(key) || "[]");
      if (!Array.isArray(data)) return;
      const seen = new Set();
      rounds = data.filter(item => {
        if (!item || typeof item.run !== "string" || seen.has(item.run)) return false;
        if (![null, "a", "b"].includes(item.pick) || !["a", "b", "undecided"].includes(item.answer)) return false;
        seen.add(item.run);
        return true;
      });
    } catch {
      localOnly();
    }
  }

  // Use the dates printed on the questions, independent of the visitor's
  // timezone or local daylight saving. Today's unanswered round is still open.
  function dailyStreak() {
    const dates = new Set(rounds.filter(round => round.pick && typeof round.day === "string")
      .map(round => Date.parse(round.day + "T00:00:00Z")).filter(Number.isFinite));
    const day = 86400000;
    let cursor = Date.parse(latest + "T00:00:00Z");
    if (!dates.has(cursor)) cursor -= day;
    let streak = 0;
    while (dates.has(cursor)) {
      streak++;
      cursor -= day;
    }
    return streak;
  }

  function score() {
    let wins = 0, plays = 0, streak = 0, matches = 0, compared = 0;
    for (const round of rounds) {
      if (!round.pick || !isSide(round.answer)) continue;
      plays++;
      if (round.pick === round.answer) {
        wins++;
        streak++;
      } else {
        streak = 0;
      }
      if (isSide(round.contrast)) {
        compared++;
        if (round.contrast === round.answer) matches++;
      }
    }
    const baseline = compared ? matches + "/" + compared : "—";
    const days = latest ? " · Daily streak " + dailyStreak() : "";
    const personal = plays ? "You " + wins + "/" + plays : "No scored rounds";
    scoreline.querySelector(".score").textContent = personal + " · Contrast alone " + baseline + " · Win streak " + streak + days;
    scoreline.hidden = !rounds.some(round => round.pick);
    copyScore.hidden = !plays;
    return wins + "/" + plays;
  }

  function showPrediction(round) {
    const open = outcome.open;
    reveal.textContent = open ? "Hide the result" : round ? "Reveal the result" : "Reveal without guessing";
    for (const option of options) {
      const side = option.dataset.pick;
      const tile = option.closest(".stimulus");
      const label = tile.querySelector(".option-label").textContent;
      tile.classList.toggle("winner", open && side === answer);
      option.disabled = Boolean(round);
      option.textContent = round
        ? (side === round.pick ? "Your pick · " : "") + label
        : "Pick " + label;
    }
    const feedback = game.querySelector(".prediction");
    if (!round?.pick) {
      feedback.textContent = open ? "Revealed without a guess · Unscored" : "";
    } else {
      feedback.textContent = !isSide(answer) ? "It’s a tie" : round.pick === answer ? "You got it!" : "Dro went the other way";
    }
  }

  function current() {
    return rounds.find(round => round.run === run);
  }

  function decide(pick) {
    // Re-read before committing in case this run was also open in another tab.
    readRounds();
    if (!current()) {
      rounds.push({run, pick, answer, contrast, day: pick ? daily : ""});
      try {
        localStorage.setItem(key, JSON.stringify(rounds));
      } catch {
        localOnly();
      }
    }
    outcome.open = true;
    showPrediction(current());
    score();
    if (pick) {
      reveal.focus();
      // On a phone the two buttons may already fill most of the viewport.
      outcome.scrollIntoView({block: "nearest"});
    }
  }

  function restore() {
    readRounds();
    outcome.open = Boolean(current());
    showPrediction(current());
    score();
  }

  async function share(withScore) {
    const question = game.querySelector(".question").textContent;
    const headline = withScore ? "I scored " + score() + " predicting Dro’s turns. " : "";
    const text = headline + question + " Can you predict which way a simulated fruit fly turned?";
    shareText.hidden = true;
    shareStatus.textContent = "";
    if (!withScore && navigator.share) {
      try {
        await navigator.share({title: "Predict Dro’s turn", text, url});
        return;
      } catch (error) {
        if (error.name === "AbortError") return;
      }
    }
    // A native share sheet and clipboard access both need browser support
    // and may be denied. Keep a plain selectable version as the last resort.
    const message = text + " " + url;
    try {
      await navigator.clipboard.writeText(message);
      shareStatus.textContent = withScore ? "Score and challenge copied." : "Challenge copied. No spoilers!";
    } catch {
      shareText.value = message;
      shareText.hidden = false;
      shareText.focus();
      shareText.select();
      shareStatus.textContent = "Copy the selected message to share the challenge.";
    }
  }

  restore();
  for (const option of options) {
    option.addEventListener("click", () => decide(option.dataset.pick));
    option.closest(".stimulus").querySelector(".option-label").hidden = true;
    option.hidden = false;
  }
  outcome.addEventListener("toggle", () => {
    if (outcome.open && !current()) decide(null);
    else showPrediction(current());
  });
  invite.addEventListener("click", () => share(false));
  invite.hidden = false;
  copyScore.addEventListener("click", () => share(true));
  window.addEventListener("pageshow", event => { if (event.persisted) restore(); });
  window.addEventListener("storage", event => { if (event.key === key || event.key === null) restore(); });
})();
