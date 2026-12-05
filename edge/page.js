(() => {
  if (globalThis.refreshTbmJev) {
    globalThis.refreshTbmJev();
    return false;
  }

  const labels = ["green", "yellow", "red"];
  const block = "p,li,h1,h2,h3,h4,h5,h6,pre,blockquote,td,th,dt,dd,figcaption,div,section,article,aside,header,footer,nav,main,button,summary";
  const product = '[data-component-type="s-search-result"][data-asin]:not([data-asin=""]), [itemscope][itemtype$="/Product"]';
  const ignored = "script,style,template,noscript,svg,canvas,textarea,input,select,[hidden],[inert],[aria-hidden='true']";
  let criterion = "";
  let strictness = 100;
  let run;

  function collect(groupProducts) {
    const groups = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!parent || parent.isContentEditable || parent.closest(ignored)) continue;
      if (!parent.checkVisibility({checkOpacity: true, checkVisibilityCSS: true, contentVisibilityAuto: false}) &&
          getComputedStyle(parent).display !== "contents") continue;

      const landmark = parent.closest("nav,aside,footer,header,[role=navigation],[role=banner],[role=complementary]");
      const link = landmark ? parent.closest("a") : null;
      const card = groupProducts ? parent.closest(product) : null;
      const localBlock = parent.closest(block) ?? parent;
      const container = card ?? link ?? localBlock;
      const role = card ? "product listing" : landmark ? landmark.localName + " " + container.localName : container.localName;

      let group = groups.at(-1);
      if (group?.container !== container) {
        if (!node.data.trim()) continue;
        group = {container, role, nodes: [], card};
        groups.push(group);
      }
      group.nodes.push({node, localBlock});
    }

    const segments = [];
    for (const {nodes, role, card, container} of groups) {
      if (card) {
        let lastBlock;
        const ranges = [];
        const parts = [];
        for (const {node, localBlock} of nodes) {
          if (lastBlock !== localBlock) parts.push(" ");
          parts.push(node.data);
          lastBlock = localBlock;
          if (!node.data.trim()) continue;
          const range = document.createRange();
          range.selectNodeContents(node);
          ranges.push(range);
        }
        const fullText = parts.join("").replace(/\s+/g, " ").trim();
        const text = fullText.length <= 2000 ? fullText
          : fullText.slice(0, 1499).replace(/[\uD800-\uDBFF]$/, "") + " … " + fullText.slice(-498).replace(/^[\uDC00-\uDFFF]/, "");
        if (text) segments.push({container, ranges, item: {role, text}, key: JSON.stringify([role, text])});
        continue;
      }
      let ranges = [];
      let parts = [];
      let length = 0;
      function flush() {
        const text = parts.join("").replace(/\s+/g, " ").trim();
        if (text) segments.push({container, ranges, item: {role, text}, key: JSON.stringify([role, text])});
        ranges = [];
        parts = [];
        length = 0;
      }

      for (const {node} of nodes) {
        for (let start = 0; start < node.length;) {
          const room = 1100 - length;
          if (room < 80) {
            flush();
            continue;
          }
          let end = Math.min(node.length, start + room);
          if (end < node.length) {
            const word = node.data.lastIndexOf(" ", end);
            if (word > start + Math.floor(room / 2)) end = word + 1;
            if (/[\uD800-\uDBFF]/.test(node.data[end - 1])) end--;
          }
          const range = document.createRange();
          range.setStart(node, start);
          range.setEnd(node, end);
          const part = node.data.slice(start, end);
          ranges.push(range);
          parts.push(part);
          length += part.length;
          start = end;
        }
      }
      flush();
    }
    return segments;
  }

  function distance(segment) {
    let best = Infinity;
    for (const range of segment.ranges) {
      if (!range.startContainer.isConnected) continue;
      const rect = range.getBoundingClientRect();
      if (!rect.width || !rect.height || rect.right <= 0 || rect.left >= innerWidth) continue;
      best = Math.min(best, Math.max(0, rect.top - innerHeight, -rect.bottom));
    }
    return best;
  }

  function makePanel(activeRun) {
    const host = document.createElement("div");
    const root = host.attachShadow({mode: "closed"});
    const css = new CSSStyleSheet();
    css.replaceSync(`
      :host { all: initial !important; position: fixed !important; right: 16px !important; bottom: 16px !important;
        z-index: 2147483647 !important; max-width: calc(100vw - 32px) !important; }
      section { box-sizing: border-box; color: #f2f5f4; background: #172229; border: 1px solid #405158;
        box-shadow: 0 8px 26px #0005; border-radius: 12px; padding: 11px 13px;
        width: max-content; max-width: 100%; font: 13px/1.45 system-ui, sans-serif; }
      header { display: flex; align-items: center; justify-content: space-between; gap: 18px; margin-bottom: 6px; }
      button { font: inherit; color: inherit; background: #314148; border: 0; border-radius: 5px; padding: 2px 8px; cursor: pointer; }
      form { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 5px 7px; margin: 7px 0 8px; }
      label { grid-column: 1 / -1; }
      input { box-sizing: border-box; min-width: 0; width: 100%; padding: 5px 7px; border: 1px solid #71828b;
        border-radius: 5px; color: #fff; background: #102026; font: inherit; }
      input::placeholder { color: #bbc8cc; }
      :focus-visible { outline: 2px solid #a4f2bd; outline-offset: 2px; }
      small { display: block; color: #d1dbdb; font-size: 12px; max-width: 285px; margin-top: 5px; }
      span + span { margin-left: 9px; }
      .green { color: #a4f2bd; } .yellow { color: #ffdf82; } .red { color: #ffb5bb; }
    `);
    root.adoptedStyleSheets = [css];
    root.innerHTML = `<section aria-label="Jev highlights"><header><strong>Jev</strong><button type="button">Stop</button></header>
      <form><label for="jev-criterion">What are you looking for?</label>
        <input id="jev-criterion" type="text" placeholder="e.g. 10 Gb SFP+ switch" maxlength="300" autocomplete="off">
        <button type="submit">Apply</button></form>
      <label for="jev-strictness">Green cutoff · <output></output></label>
      <input id="jev-strictness" type="range" min="25" max="100" step="25" aria-label="Green match cutoff">
      <div><span class="green"></span><span class="yellow"></span><span class="red"></span></div>
      <small role="status">Scanning text in view…</small></section>`;
    root.querySelector("header button").addEventListener("click", () => {
      chrome.storage.local.set({enabled: false}).catch(() => {});
    });
    const input = root.querySelector("input");
    const slider = root.querySelector("#jev-strictness");
    const percent = root.querySelector("output");
    activeRun.showStrictness = () => {
      slider.value = String(strictness);
      percent.textContent = strictness + "%";
      slider.setAttribute("aria-valuetext", strictness + "%");
    };
    activeRun.showStrictness();
    slider.addEventListener("input", () => {
      strictness = slider.valueAsNumber;
      activeRun.showStrictness();
      repaint(activeRun);
    });
    slider.addEventListener("change", () => chrome.storage.local.set({strictness: slider.valueAsNumber}));
    const green = root.querySelector(".green");
    const yellow = root.querySelector(".yellow");
    function updateLegend() {
      green.textContent = criterion ? "● Match" : "● High quality";
      yellow.textContent = criterion ? "● Partial / unclear" : "● Mediocre";
    }
    root.querySelector(".red").textContent = "● Ignore";
    input.value = criterion;
    updateLegend();
    activeRun.showCriterion = () => {
      input.value = criterion;
      updateLegend();
    };
    root.querySelector("form").addEventListener("submit", event => {
      event.preventDefault();
      const next = input.value.trim();
      if (criterion === next) {
        if (activeRun.error) reset(activeRun);
      } else {
        chrome.storage.local.set({criterion: next}).catch(error => {
          activeRun.status.textContent = error.message;
        });
      }
    });
    document.documentElement.append(host);
    activeRun.panel = host;
    activeRun.status = root.querySelector("small");
  }

  function repaint(activeRun) {
    const ratings = new Map();
    for (const {key, container, item} of activeRun.segments) {
      const score = activeRun.cache.get(key);
      if (score === undefined) continue;
      const label = score >= strictness ? "green" : score > 0 ? "yellow" : "red";
      if (!ratings.has(container)) ratings.set(container, {green: 0, yellow: 0, red: 0});
      ratings.get(container)[label] += item.text.length;
    }
    for (const el of activeRun.marked) {
      if (!ratings.has(el)) el.removeAttribute("data-tbm-jev-box");
    }
    for (const [el, weights] of ratings) {
      const most = Math.max(...Object.values(weights));
      const winners = labels.filter(label => weights[label] === most);
      el.setAttribute("data-tbm-jev-box", winners.length === 1 ? winners[0] : "yellow");
    }
    activeRun.marked = new Set(ratings.keys());
  }

  function schedule(activeRun, delay = 120) {
    if (activeRun !== run || document.hidden || activeRun.error || activeRun.busy || activeRun.timer) return;
    activeRun.timer = setTimeout(() => {
      activeRun.timer = 0;
      scan(activeRun);
    }, delay);
  }

  async function scan(activeRun) {
    if (activeRun !== run || document.hidden) return;
    if (activeRun.dirty) {
      activeRun.segments = collect(Boolean(criterion));
      activeRun.dirty = false;
      repaint(activeRun);
    }

    const candidates = activeRun.segments
      .filter(({key}) => !activeRun.cache.has(key))
      .map(segment => ({segment, distance: distance(segment)}))
      .filter(candidate => candidate.distance <= 160)
      .sort((a, b) => a.distance - b.distance);
    const unseen = new Map();
    for (const {segment} of candidates) {
      unseen.set(segment.key, segment.item);
      if (unseen.size === 5) break;
    }

    if (!unseen.size) {
      activeRun.status.textContent = activeRun.segments.length
        ? "Scroll to classify more text."
        : "Waiting for readable text…";
      return;
    }

    const revision = activeRun.revision;
    activeRun.busy = true;
    let paused = false;
    activeRun.status.textContent = "Scanning text in view…";
    try {
      const result = await chrome.runtime.sendMessage({type: "jev:classify", criterion, scored: true, items: [...unseen.values()]});
      if (activeRun !== run || activeRun.revision !== revision) return;
      if (result?.paused) {
        paused = true;
        return;
      }
      if (result?.error) throw new Error(result.error);
      if (result?.scores?.length !== unseen.size || !result.scores.every(score => [0,25,50,75,100].includes(score))) {
        throw new Error("Jev returned an incomplete classification.");
      }
      [...unseen.keys()].forEach((key, index) => activeRun.cache.set(key, result.scores[index]));
      if (!activeRun.dirty) repaint(activeRun);
    } catch (error) {
      if (activeRun !== run || activeRun.revision !== revision) return;
      activeRun.error = true;
      activeRun.status.textContent = `${error.message} Click Apply to retry.`;
    } finally {
      activeRun.busy = false;
      if (!paused || activeRun.resumed) schedule(activeRun, 30);
      activeRun.resumed = false;
    }
  }

  function stop() {
    if (!run) return;
    const previous = run;
    run = null;
    clearTimeout(previous.timer);
    previous.observer.disconnect();
    previous.events.abort();
    previous.panel.remove();
    for (const el of previous.marked) el.removeAttribute("data-tbm-jev-box");
  }

  function reset(activeRun) {
    activeRun.revision++;
    activeRun.cache.clear();
    activeRun.dirty = true;
    activeRun.error = false;
    repaint(activeRun);
    activeRun.showCriterion();
    activeRun.status.textContent = "Scanning text in view…";
    schedule(activeRun, 0);
  }

  function start() {
    const activeRun = {dirty: true, revision: 0, cache: new Map(), segments: [], marked: new Set(), events: new AbortController()};
    run = activeRun;
    makePanel(activeRun);

    activeRun.observer = new MutationObserver(() => {
      activeRun.dirty = true;
      schedule(activeRun);
    });
    activeRun.observer.observe(document.body, {
      subtree: true, childList: true, characterData: true, attributes: true,
      attributeFilter: ["class", "style", "hidden", "inert", "aria-hidden", "open", "contenteditable"],
    });

    const options = {capture: true, passive: true, signal: activeRun.events.signal};
    window.addEventListener("scroll", () => schedule(activeRun), options);
    window.addEventListener("resize", () => {
      activeRun.dirty = true;
      schedule(activeRun);
    }, options);
    schedule(activeRun, 0);
  }

  let refreshNumber = 0;
  async function sync() {
    const current = ++refreshNumber;
    const settings = await chrome.storage.local.get(["enabled", "criterion", "strictness"]);
    if (current !== refreshNumber) return;
    if (!settings.enabled) {
      stop();
      return;
    }
    const next = settings.criterion ?? "";
    const savedCutoff = [25,50,75,100].includes(settings.strictness) ? settings.strictness : 100;
    if (strictness !== savedCutoff) {
      strictness = savedCutoff;
      if (run) { run.showStrictness(); repaint(run); }
    }
    const changed = criterion !== next;
    criterion = next;
    if (!run) {
      if (!document.hidden && document.body) start();
    } else if (changed) {
      reset(run);
    } else {
      if (run.busy && !document.hidden) run.resumed = true;
      schedule(run, 0);
    }
  }
  const refresh = () => sync().catch(() => stop());
  globalThis.refreshTbmJev = refresh;
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === "local" && (changes.enabled || changes.criterion || changes.strictness)) refresh();
  });
  document.addEventListener("visibilitychange", refresh);
  window.addEventListener("pageshow", refresh);
  refresh();
  return true;
})();
