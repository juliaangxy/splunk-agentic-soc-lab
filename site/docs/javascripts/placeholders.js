// Placeholders: every <LIKE_THIS> inside code is wrapped in <span class="ph">, so it stands out. Values entered in the
// "Your values" form (Before you start) are kept in this browser's local storage and replace the placeholders in the
// page, so the copy buttons copy the filled-in text. {0}, {1}, ... are never touched: SOAR fills those.
(function () {
  var KEY = "soclab-values";
  var FIELDS = [
    ["ES_URL", "https://es-xxxx.splunk.show"],
    ["SOAR_URL", "https://soar-xxxx.splunk.show"],
    ["API_BASE_URL", "https://abc123.execute-api.us-east-1.amazonaws.com/lab"],
    ["API_KEY", "your API key"],
    ["CONTAINER_HOST", "option 3 only: 192.168.1.50"],
    ["TEST_RUN", "your latest test batch, e.g. run-k7m2qp"]
  ];
  // Placeholders with a default: shown filled in with it until the reader types their own (Part III-B, option 2).
  var DEFAULTS = { AWS_REGION: "us-east-1", STACK_NAME: "soclab-kb" };
  var PH = /<([A-Z][A-Z0-9_]*)>/g;

  function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function save(v) { localStorage.setItem(KEY, JSON.stringify(v)); }

  // Wrap placeholders in one code element, even when syntax highlighting split one across several spans.
  function wrap(code) {
    if (code.dataset.phDone) return;
    code.dataset.phDone = "1";
    var nodes = [], text = "", walker = document.createTreeWalker(code, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) { nodes.push({ n: walker.currentNode, s: text.length }); text += walker.currentNode.nodeValue; }
    var matches = [], m;
    PH.lastIndex = 0;
    while ((m = PH.exec(text))) matches.push({ s: m.index, e: m.index + m[0].length, name: m[1] });
    for (var i = matches.length - 1; i >= 0; i--) {
      var mt = matches[i], parts = [];
      nodes.forEach(function (x) {
        var a = Math.max(mt.s, x.s), b = Math.min(mt.e, x.s + x.n.nodeValue.length);
        if (a < b) parts.push({ x: x, a: a - x.s, b: b - x.s });
      });
      if (!parts.length) continue;
      // Put the whole placeholder in the first piece's text node, empty the rest, then wrap that piece.
      var first = parts[0], tn = first.x.n;
      parts.slice(1).reverse().forEach(function (p) {
        var v = p.x.n.nodeValue; p.x.n.nodeValue = v.slice(0, p.a) + v.slice(p.b);
      });
      var v0 = tn.nodeValue;
      tn.nodeValue = v0.slice(0, first.a) + "<" + mt.name + ">" + v0.slice(first.b);
      var r = document.createRange();
      r.setStart(tn, first.a); r.setEnd(tn, first.a + mt.name.length + 2);
      var span = document.createElement("span");
      span.className = "ph"; span.dataset.ph = mt.name; span.title = "Replace with your " + mt.name;
      r.surroundContents(span);
    }
  }

  function fill() {
    var v = load();
    document.querySelectorAll(".md-typeset .ph").forEach(function (s) {
      // Fill code blocks and table values; prose and the first column of a table (where placeholders are defined)
      // keep the placeholder's name.
      var td = s.closest("td");
      if (!s.closest("pre") && !(td && td.cellIndex > 0)) return;
      var name = s.dataset.ph, val = v[name] || DEFAULTS[name];
      if (val) { s.textContent = val; s.classList.add("ph-filled"); s.title = "Your " + name + " (change it in Before you start)"; }
      else { s.textContent = "<" + name + ">"; s.classList.remove("ph-filled"); s.title = "Replace with your " + name; }
    });
  }

  function form() {
    var box = document.getElementById("lab-values");
    if (!box || box.dataset.done) return;
    box.dataset.done = "1";
    var v = load();
    var html = "<h4>Your values</h4><div class='lv-grid'>";
    FIELDS.forEach(function (f) {
      html += "<label for='lv-" + f[0] + "'>&lt;" + f[0] + "&gt;</label><input id='lv-" + f[0] + "' data-name='" + f[0] +
        "' placeholder='" + f[1] + "' autocomplete='off' spellcheck='false'" + (f[0] === "API_KEY" ? " type='password'" : "") + ">";
    });
    html += "</div><div class='lv-actions'><button type='button' class='lv-save'>Fill in the guide</button>" +
      "<button type='button' class='lv-clear'>Clear</button><span class='lv-status'></span></div>";
    box.innerHTML = html;
    box.querySelectorAll("input").forEach(function (i) { i.value = v[i.dataset.name] || ""; });
    var status = box.querySelector(".lv-status");
    box.querySelector(".lv-save").addEventListener("click", function () {
      var nv = {};
      Object.keys(DEFAULTS).concat(["DOCKER_API_KEY"]).forEach(function (k) { if (v[k]) nv[k] = v[k]; });  // kept: set in Part III-B
      box.querySelectorAll("input").forEach(function (i) {
        var val = i.value.trim().replace(/\/+$/, "");
        if (val) nv[i.dataset.name] = val;
      });
      save(nv); fill();
      status.textContent = "Saved in this browser. Every page now shows your values.";
    });
    box.querySelector(".lv-clear").addEventListener("click", function () {
      localStorage.removeItem(KEY);
      box.querySelectorAll("input").forEach(function (i) { i.value = ""; });
      fill(); status.textContent = "Cleared.";
    });
  }

  // Part III-B option 2: region and stack name, applied to the commands as you type.
  function opt2form() {
    var box = document.getElementById("opt2-values");
    if (!box || box.dataset.done) return;
    box.dataset.done = "1";
    box.innerHTML = "<h4>Your AWS values</h4><div class='lv-grid'>" +
      "<label for='ov-AWS_REGION'>&lt;AWS_REGION&gt;</label><input id='ov-AWS_REGION' data-name='AWS_REGION' autocomplete='off' spellcheck='false'>" +
      "<label for='ov-STACK_NAME'>&lt;STACK_NAME&gt;</label><input id='ov-STACK_NAME' data-name='STACK_NAME' autocomplete='off' spellcheck='false'>" +
      "</div><div class='lv-actions'><span class='lv-status'>The commands below update as you type. Tested in us-east-1.</span></div>";
    var v = load();
    box.querySelectorAll("input").forEach(function (i) {
      var n = i.dataset.name;
      i.value = v[n] || ""; i.placeholder = DEFAULTS[n];
      i.addEventListener("input", function () {
        var cur = load(), val = i.value.trim();
        if (val) cur[n] = val; else delete cur[n];
        save(cur); fill();
      });
    });
  }

  // Part III-B option 3: the reader's own key (never the shared lab key) and the container host.
  function opt3form() {
    var box = document.getElementById("opt3-values");
    if (!box || box.dataset.done) return;
    box.dataset.done = "1";
    box.innerHTML = "<h4>Your values</h4><div class='lv-grid'>" +
      "<label for='ov-DOCKER_API_KEY'>&lt;DOCKER_API_KEY&gt;</label><input id='ov-DOCKER_API_KEY' data-name='DOCKER_API_KEY' placeholder='any long random string' autocomplete='off' spellcheck='false'>" +
      "<label for='ov-CONTAINER_HOST'>&lt;CONTAINER_HOST&gt;</label><input id='ov-CONTAINER_HOST' data-name='CONTAINER_HOST' placeholder='the host address as SOAR sees it, e.g. 192.168.1.50' autocomplete='off' spellcheck='false'>" +
      "</div><div class='lv-actions'><button type='button' class='lv-save'>Generate a key</button>" +
      "<span class='lv-status'>The commands update as you type. Your key also becomes the &lt;API_KEY&gt; in the rest of the guide.</span></div>";
    var v = load();
    box.querySelectorAll("input").forEach(function (i) {
      var n = i.dataset.name;
      i.value = v[n] || "";
      i.addEventListener("input", function () {
        var cur = load(), val = i.value.trim();
        if (val) cur[n] = val; else delete cur[n];
        if (n === "DOCKER_API_KEY") { if (val) cur.API_KEY = val; }
        save(cur); fill();
      });
    });
    box.querySelector(".lv-save").addEventListener("click", function () {
      var a = new Uint8Array(24); crypto.getRandomValues(a);
      var k = Array.prototype.map.call(a, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      var i = document.getElementById("ov-DOCKER_API_KEY");
      i.value = k; i.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }

  function run() {
    document.querySelectorAll(".md-typeset code").forEach(wrap);
    form(); opt2form(); opt3form(); fill();
  }
  if (window.document$ && window.document$.subscribe) window.document$.subscribe(run);
  else document.addEventListener("DOMContentLoaded", run);
})();
