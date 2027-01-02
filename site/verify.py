import argparse
import collections
from decimal import Decimal, ROUND_HALF_UP
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import tempfile
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
ORIGIN = "https://harpoon.jdimarco.com"
PALETTE = set("""
    0B0A0B 100205 180207 220308 3A040E 42050F 4B0611 5C0816 6B0A1B 7C0F20 9E1429
    B81D33 D12B42 EDE4D2 E2D4BC D0C0A4 988E84 F6F5F2 FFFFFF E2E0DB 211E20
    1D1B1C 2D292A 544E4F 5F585A 6B6466 A39B94 484649
""".split())
RELEASES = "https://github.com/jackdimarco/harpoon/releases/latest"
BREW_INSTALL = "brew install jackdimarco/tap/harpoon"
BREW_COPY = f'<div class="run brew" data-copy="Copy Homebrew install command"><code>{BREW_INSTALL}</code></div>'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags = collections.defaultdict(list)
        self.ids = set()
        self.refs = []
        self.text = []
        self.feed(source)
        self.close()

    def handle_data(self, data):
        self.text.append(data)

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        self.tags[tag].append(attr)
        require(not any(key.startswith("on") for key in attr), f"Inline event in {tag}")
        if "id" in attr:
            key = attr["id"]
            require(key not in self.ids, f"Duplicate ID: {key}")
            self.ids.add(key)
        if tag == "meta" and attr.get("property") == "og:image":
            require(attr["content"] == ORIGIN + "/assets/social/open-graph.png",
                    "Link previews must use the published image")
            self.refs.append("/assets/social/open-graph.png")
        for field in ("href", "src", "data-src"):
            if field in attr:
                self.refs.append(attr[field])
        if tag == "img":
            require("alt" in attr, f"Image missing alt text: {attr}")
        if tag != "a" and not (tag == "link" and attr.get("rel") == "canonical"):
            require(not attr.get("src", attr.get("href", "")).startswith(("http", "//")),
                    f"Remote dependency: {attr}")


def verify_assets(pages, files):
    for name, source in files.items():
        if name in pages:
            page = pages[name]
            canonical = ORIGIN + "/" + name.removesuffix("index.html")
            require([s.get("href") for s in page.tags["link"] if s.get("rel") == "canonical"] == [canonical]
                    and [s.get("content") for s in page.tags["meta"] if s.get("property") == "og:url"] == [canonical]
                    and "/assets/social/open-graph.png" in page.refs, f"Incorrect sharing metadata in {name}")
            refs = page.refs
        elif name.endswith(".css"):
            refs = re.findall(r"""url\(['"]?([^'")]+)""", source)
        else:
            continue
        base = ROOT / name
        for ref in refs:
            url = urlsplit(ref)
            if url.scheme or url.netloc:
                require(ref.startswith("https://"), f"Unexpected URL: {ref}")
                continue
            parent = ROOT if url.path.startswith("/") else base.parent
            target = (parent / url.path.lstrip("/")).resolve() if url.path else base
            if target.is_dir():
                target /= "index.html"
            require(target.is_relative_to(ROOT) and target.is_file() and target.stat().st_size,
                    f"Missing file from {name}: {ref}")
            if url.fragment:
                path = target.relative_to(ROOT).as_posix()
                require(path in pages and url.fragment in pages[path].ids, f"Missing target from {name}: {ref}")

    for folder, original in (("fonts", "assets/fonts"), ("screens", "docs/assets")):
        for path in (ROOT / "assets" / folder).iterdir():
            if path.suffix == ".woff2":
                require(path.read_bytes()[:4] == b"wOF2" and (ROOT.parent / original / path.with_suffix(".ttf").name).is_file(),
                        f"Invalid web font or missing source: {path}")
                continue
            original_file = ROOT.parent / original / path.name
            require(path.read_bytes() == original_file.read_bytes(), f"Stale copy: {path}")

    require(not any(ROOT.rglob("node_modules")), "Unexpected dependency directory")


def verify_budget(name, page, limit):
    resources = {ROOT / name}
    for tag in page.tags["script"] + page.tags["link"] + page.tags["img"]:
        src = tag.get("src") or tag.get("href")
        if not src or tag.get("rel") in {"apple-touch-icon", "canonical"}:
            continue
        path = (ROOT / name).parent.joinpath(src).resolve()
        resources.add(path)
        if path.suffix == ".css":
            for url in re.findall(r"""url\(['"]?([^'")]+)""", path.read_text(encoding="utf-8")):
                resources.add((path.parent / url).resolve())
    total = sum(path.stat().st_size for path in resources)
    require(total <= limit, f"{name} exceeds the {limit:,} byte initial load budget: {total:,}")
    print(f"{name}: {total:,} / {limit:,} bytes before compression")


def check_source(name, source):
    require(not re.search(r"\u2014|&mdash;|&#(?:8212|x2014);", source, re.I),
            f"Unexpected punctuation in {name}")
    for color in re.findall(r"(?<!&)#([0-9a-f]{3,8})\b", source, re.I):
        require(len(color) in (6, 8) and color[:6].upper() in PALETTE,
                f"Off-palette color #{color} in {name}")
    require(not re.search(r"\b\w*(?:orange|amber|yellow|peach|gold|coral|salmon|tomato)\w*\b"
                          r"|\b(?:rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\s*\(", source, re.I),
            f"Use approved palette hex values in {name}")
    if name.endswith((".js", ".css")):
        require(not re.search(r"\bv\d+\.\d+|\b\d+\.\d+\.\d+\b", source, re.I),
                f"Unexpected version outside methodology in {name}")
    if name.endswith(".js") and shutil.which("node"):
        subprocess.run(["node", "--check", str(ROOT / name)], check=True)


def verify_scenes(page, files):
    canvases = page.tags["canvas"]
    scenes = [canvas.get("data-scene") for canvas in canvases]
    require(scenes == ["currents", "draft", "sonar", "cargo", "beacon", "seabed"],
            "Expected a boat, four feature illustrations and a seabed")
    for canvas in canvases:
        require("tabindex" not in canvas and canvas.get("role") in (None, "img"),
                f"Interactive canvas: {canvas}")
    for canvas in (canvases[0], canvases[-1]):
        require(canvas.get("aria-hidden") == "true", "Hero and footer must be decorative")
    for canvas in canvases[1:-1]:
        require(canvas.get("role") == "img" and canvas.get("aria-label"),
                "Feature illustrations need a text alternative")
    js = files["canvases.js"]
    ocean = js[js.index("function boatLayout("):js.index("function draft(")]
    require("createImageData" not in ocean and not re.search(r"scarlet|#(?:B81D33|D12B42)", ocean, re.I),
            "Keep the ocean illustrations in the deep garnet palette")
    footer = ocean[ocean.index("function seabed("):]
    require("wreck(c," in footer and "anglerfish(c," in footer and "waves(" not in footer
            and ".ellipse(" not in footer, "Expected a shipwreck and anglerfish without surface waves")
    require("One sonar sweep represents listing 500 pods" in canvases[2].get("aria-label", ""),
            "Explain the sonar comparison to screen readers")
    app = files["app.js"]
    require('root.classList.add("theme-switching")' in app and 'root.classList.remove("theme-switching")' in app
            and 'document.dispatchEvent(new Event("harpoon-theme"))' in app
            and 'document.addEventListener("harpoon-theme", repaint)' in js
            and 'for (const canvas of active)' in js and 'states.keys()' not in js
            and ":root.theme-switching * { transition: none !important;" in files["styles.css"],
            "Theme changes must update styles and visible scenes together")
    require("IntersectionObserver" in js and "prefers-reduced-motion" in js,
            "Missing motion controls")
    interactions = re.findall(r'(\w+)\??\.addEventListener\("((?:pointer|mouse|touch|click|key)\w*)"', js)
    require(interactions == [("hero", "pointermove"), ("hero", "pointerleave")]
            and 'motion.matches || event.pointerType !== "mouse"' in js,
            "Only the boat may respond to mouse hover, with reduced motion off")
    require(not re.search(r"canvas|currents|seabed|\.hero\b|cloneNode", app + files["showcase.js"], re.I),
            "App controls must not bind to scenes")
    require(not re.search(r"(?:canvas|context|target)\.addEventListener|\.on\w+\s*=", js),
            "Canvas event handlers are not permitted")
    css = files["styles.css"] + files["home.css"]
    require("pointer-events" not in css and
            not re.search(r"\bcanvas[^{}]*\{[^}]*(?:cursor|touch-action)\s*:", css),
            "Unexpected interaction styling on canvas")


def matches_excerpt(sample, actual):
    if isinstance(sample, dict):
        return isinstance(actual, dict) and all(
            k in actual and matches_excerpt(v, actual[k]) for k, v in sample.items())
    if isinstance(sample, list):
        return isinstance(actual, list) and all(
            any(matches_excerpt(item, entry) for entry in actual) for item in sample)
    return sample == actual


def check_tool(binary, args, call, excerpt):
    messages = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05",
         "capabilities": {}, "clientInfo": {"name": "site", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/call", "params": call},
    ]
    request = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
    proc = subprocess.run([binary, "--demo", *args], input=request, text=True,
                          capture_output=True, check=True, timeout=10)
    response = json.loads(proc.stdout.splitlines()[-1])
    require(response.get("id") == 2 and "result" in response and not response["result"].get("isError"),
            f"MCP call failed: {call}")
    result = json.loads(response["result"]["content"][0]["text"])
    require(matches_excerpt(excerpt, result), f"Stale MCP example: {call}")


def verify_examples(page, html, binary):
    modes = [item for item in page.tags["input"] if item.get("name") == "interface"]
    require([(item.get("value"), "checked" in item) for item in modes] ==
            [("desktop", True), ("cli", False), ("mcp", False)]
            and all(item.get("type") == "radio" for item in modes), "Invalid workstation interfaces")
    examples = {
        "crash": ("explain", "explain_failure", {}, "findings", "503 Service Unavailable"),
        "topology": ("--k8s topology", "get_topology", {}, "broken_services", "selector matches 0 pods"),
        "logs": ("logs --stack shop --errors", "tail_stack_logs", {"stack": "shop", "only_errors": True},
                 "lines", "database ping failed"),
    }
    for name, (cli, tool, arguments, field, evidence) in examples.items():
        panel = html.split(f'<div id="{name}" role="tabpanel"', 1)[1].split('</section>', 1)[0].split('<div id="', 1)[0]
        require(re.findall(r'data-interface="(\w+)"', panel) == ["desktop", "cli", "mcp"],
                f"Missing interface in {name}")
        command, question = re.findall(r'<div class="run"[^>]*><code>(.*?)</code>', panel)
        require(command == f"harpoon {cli}" and question and not question.startswith("harpoon "),
                f"Expected a CLI command and an agent question for {name}")
        require('<details class="exchange">' in panel and f'<code>{tool}</code>' in panel
                and "Example answer" in panel and "Example output" in panel, f"Missing usage example for {name}")
        outputs = re.findall(r"<pre>(.*?)</pre>", panel, re.S)
        require(len(outputs) == 3, f"Missing output for {name}")
        text, call, result = outputs
        require("<mark>" in text, f"Highlight evidence for {name}")
        text = "".join(Page(text).text)
        require(json.loads(call) == {"name": tool, "arguments": arguments},
                f"Incorrect MCP tool call for {name}")
        require(json.loads(result).get(field) and evidence in result and evidence in text,
                f"CLI and MCP examples disagree for {name}")
        if binary:
            output = subprocess.check_output([binary, "--demo", *cli.split()], text=True, timeout=10)
            require(text in output, f"Outdated CLI example for {name}")
            args = ["--k8s", "mcp"] if cli.startswith("--k8s") else ["mcp"]
            check_tool(binary, args, json.loads(call), json.loads(result))


def verify_page(page, html, app, binary):
    require(len(page.tags["title"]) == 1 and "<title>Harpoon</title>" in html, "Unexpected browser tab title")
    require(html.index("</header>") < html.index("<main>") and 'href="#headline"' in html,
            "Keep site navigation before the main landmark and provide a skip link")
    verify_examples(page, html, binary)
    require(len(page.tags["section"]) == 4 and len(page.tags["article"]) == 8,
            "Expected hero, four features, workstation and four charts")
    screens = [img["data-src"] for img in page.tags["img"] if "data-src" in img and "src" not in img]
    require(screens == [f"assets/screens/{name}.png" for name in
                        ("explain-docker", "topology-k8s", "logs-grep-docker")]
            and len(page.tags["dialog"]) == 1 and len(page.tags["figure"]) == 3,
            "Expected Explain, Topology and Logs with a shared dialog")
    tabs = [tag for tag in page.tags["button"] if tag.get("role") == "tab"]
    require(len(tabs) == 3 and html.count('role="tablist"') == 1, "Missing workstation switcher")
    panels = [tag for tag in page.tags["div"] if tag.get("role") == "tabpanel"]
    require(len(panels) == len(tabs), "Each task must have a tab panel")
    for index, (tab, panel) in enumerate(zip(tabs, panels)):
        require(panel.get("role") == "tabpanel" and tab.get("aria-controls") == panel["id"]
                and tab["id"] == panel.get("aria-labelledby")
                and tab.get("aria-selected") == str(index == 0).lower()
                and tab.get("tabindex", "0") == ("-1" if index else "0")
                and ("hidden" in panel) == (index != 0), "Incorrect tab binding or initial state")
    captions = re.findall(r"<figcaption>(.*?)</figcaption>", html, re.S)
    require(len(set(captions)) == 3 and all(text.count("<li>") == 3 for text in captions),
            "Each view needs three distinct callouts")
    theme = next((attr for attr in page.tags["button"] if attr.get("id") == "theme"), {})
    require(theme.get("title") == "Switch theme (Alt+M)" and theme.get("aria-label")
            and theme.get("aria-keyshortcuts") == "Alt+m" and "&& event.altKey" in app
            and re.search(r'<button id="theme"[^>]*>\s*<svg[^>]*><use href="#contrast"/></svg>\s*</button>', html),
            "Theme control must be an accessible icon-only button")
    require("benchmarks.md" not in html.lower(), "The benchmark report must be self-contained")
    require(all("open" not in tag for tag in page.tags["details"])
            and html.count("<summary>Benchmark methodology</summary>") == 1,
            "Keep benchmark methodology and setup details collapsed by default")
    outside = re.sub(r"<details>.*?</details>", "", html, flags=re.S)
    require(not re.search(r"\bv\d+\.\d+|(?<![.\d])\d+\.\d+\.\d+(?![.\d])|\bharpoon\s+(?:version\s+)?\d+\.\d+"
                          r"|(?:click|tap) the sea", outside, re.I),
            "Unexpected release number or interactive prompt")
    require(len(page.tags["h1"]) == 1, "Expected one headline")
    heading = Page(html.split("<h1", 1)[1].split(">", 1)[1].split("</h1>", 1)[0])
    require(" ".join("".join(heading.text).split()) == "Native diagnostics for Docker & Kubernetes."
            and "<h2>Read-only MCP</h2>" in html, "Unexpected headline or MCP label")
    header = Page(html.split("<header", 1)[1].split(">", 1)[1].split("</header>", 1)[0])
    require(header.refs.count("docs/") == 1 and len(header.tags["button"]) == 1,
            "Expected a documentation link and theme control")
    hero = html.split("</section>", 1)[0]
    require(hero.count(BREW_COPY) == 1, "Missing copyable Homebrew command in the hero")
    require("--demo" not in html + app and "agent-setup" not in html and 'class="command"' not in hero,
            "Keep setup in the documentation and real examples on the homepage")
    require(page.refs.count(RELEASES) == 1 and RELEASES in hero and 'class="start-link" href="docs/' in hero,
            "Expected release and getting started links in the hero")
    require(len(page.tags["footer"]) == 1, "Expected one footer")
    footer_html = html.split("<footer", 1)[1].split(">", 1)[1].split("</footer>", 1)[0]
    footer = Page(footer_html)
    require(" ".join("".join(footer.text).split()) == "MIT Written in Blood GitHub Benchmarks Docs"
            and len(footer.tags["a"]) == 5 and not footer.tags["img"] and not footer.tags["button"],
            "Footer should contain only the current and colophon links")
    require(len(re.findall(r'</a>\s*<span aria-hidden="true"></span>\s*<a\b', footer_html)) == 4,
            "Footer separators must sit outside the clickable links")


def verify_series(css):
    require("h1 span { display: block;" in css
            and "100svh" not in css, "Expected a compact desktop hero with a two-line headline")
    require(re.search(r"\.charts \{ grid-template-columns: repeat\(2,", css)
            and "footer nav {" in css and "color: var(--secondary)" in css.split("footer nav {", 1)[1].split("}")[0],
            "Expected two chart columns and theme-aware colophon links")
    require(".frame::after, .screen::after" in css, "Unmasked workstation version")
    primaries = re.findall(r"--primary-bar:\s*(#[\da-f]+);", css, re.I)
    baselines = re.findall(r"--baseline-bar:\s*(#[\da-f]+);", css, re.I)
    require(primaries == ["#B81D33", "#5C0816"] and len(baselines) == 2
            and baselines[0] in {"#544E4F", "#5F585A"} and baselines[1] in {"#A39B94", "#988E84"},
            "Harpoon must be red and baselines neutral in both themes")
    for selector, series in (("dd::after", "primary"), (".native dd::after", "primary"),
                             (".single dd::after", "baseline"), (".legend span::before", "primary"),
                             (".legend span + span::before", "baseline")):
        rule = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
        require(rule and f"var(--{series}-bar)" in rule[1], f"Incorrect chart color: {selector}")


def verify_hulls(js, html, disk, memory):
    measurements = re.findall(r'const (?:skiff|ship)Stats = \{ name: "([^"]+)", disk: ([\d.]+), pss: ([\d.]+) \}', js)
    expected = [(name, disk[name], memory[view]) for name, view in
                (("Harpoon", "Harpoon · Docker"), ("Podman Desktop", "Podman Desktop"))]
    require(measurements == expected, "Hull measurements disagree with desktop results")
    card = html.split('data-scene="draft"', 1)[1].split("</article>", 1)[0]
    require(re.findall(r"(\d+\.\d+) MiB", card.split("</canvas>", 1)[1]) ==
            [disk["Harpoon"], disk["Podman Desktop"]], "Incorrect disk footprint caption")
    for name, size, pss in expected:
        require(name in card and f"{size} MiB on disk" in card and f"{round(float(pss))} MiB of memory" in card,
                f"Incorrect hull description for {name}")
    if not shutil.which("node"):
        return
    model = js[js.index("    const skiffStats"):js.index("    function draft(")]
    test = """
        const areaRatio = shipArea / (skiffArea * skiffScale ** 2);
        if (!(Math.abs(areaRatio - shipStats.disk / skiffStats.disk) < 1e-8)) {
            throw Error("Hull areas must scale with extracted size");
        }
        if (!(skiffDraft > 0 && skiffDraft < 20 * skiffScale && shipDraft < 116 &&
              Math.abs(shipDraft / skiffDraft - shipStats.pss / skiffStats.pss) < 1e-8)) {
            throw Error("Draft must scale with memory use and leave both decks above water");
        }
    """
    subprocess.run(["node", "-"], input=model + test, text=True, check=True)


def verify_sonar(js, times):
    measured = re.search(r"const podListingMs = \{ Harpoon: ([\d.]+), kubectl: ([\d.]+) \}", js)
    require(measured and list(measured.groups()) == times, "Sonar times disagree with pod listing medians")
    if not shutil.which("node"):
        return
    model = js[js.index("    const podListingMs"):js.index("    function scope(")]
    test = """
        const { PI } = Math;
        for (const latency of Object.values(podListingMs)) {
            const period = latency / 4;
            for (const turns of [0, .1, .5, .99, 1.25, 8.5]) {
                const angle = sweepAngle(turns * period, latency);
                const expected = 2 * PI * turns - PI / 2;
                if (!(Math.cos(angle - expected) > 1 - 1e-10)) {
                    throw Error("Sonar sweep lost its timing scale");
                }
            }
        }
    """
    subprocess.run(["node", "-"], input=model + test, text=True, check=True)


def verify_measurements(evidence, chart, js, html):
    def display(n):
        return str(Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    receipt = json.loads((ROOT.parent / "docs/benchmarks/linux-v0.2.0.json").read_text(encoding="utf-8"))
    require(receipt["harpoon"] in html and receipt["desktop"]["Harpoon"]["sha256"] in evidence
            and receipt["fixture_sha256"] in evidence,
            "Missing benchmark release or digest")
    pod_list = receipt["pod_list"]
    times = {}
    for mode in ("harpoon", "raw", "columns", "full"):
        samples = pod_list[mode]["normalized_ms"]
        require(len(samples) == 30 and abs(median(samples) - pod_list["summary"][mode]["normalized_ms"]) <= 0.00051,
                f"Invalid paired measurements for {mode}")
        times[mode] = display(median(samples))
    require(all(len(v) == 20 for v in receipt["kind_ms"].values()), "Missing live triage samples")
    live = {k: display(median(v)) for k, v in receipt["kind_ms"].items()}
    listings = {
        "500 pods · raw API": [times["harpoon"], times["raw"]],
        "500 pods · custom columns": [times["harpoon"], times["columns"]],
        "500 pods · full JSON": [times["harpoon"], times["full"]],
        "Live triage · warm proxy": [live["warm"], live["kubectl"]],
        "Live triage · cold start": [live["cold"], live["kubectl"]],
    }
    tokens = receipt["tokens"]
    compose = receipt["context"]
    require(compose["requests"] == 6 and compose["filtered"]["errors"] == 213 and
            "213 tokens" in html and "six Docker requests" in html, "Missing filtered Compose comparison")

    def pair(runtime, source, baseline):
        return [f"{tokens[runtime][key]['o200k_base']:,}" for key in (source, baseline)]

    context = {
        "Compose stack crash": pair("docker", "compose_mcp", "compose_raw"),
        "30-pod cluster triage": pair("kubernetes", "cluster_mcp", "cluster_raw"),
        "Noisy pod (200 log lines)": pair("kubernetes", "noisy_mcp", "tailed_raw"),
        "Compose · known peer": [f"{compose['mcp'] + compose['tools']:,}", f"{compose['filtered']['tail-20']:,}"],
    }
    disk = {name: display(entry["bytes"] / 2**20) for name, entry in receipt["desktop"].items()}
    memory = {name: display(n) for name, n in receipt["launch_pss_mib"].items()}
    expected = list(listings.items()) + list(context.items())
    expected.extend((name, [value]) for group in (disk, memory) for name, value in group.items())
    for row in receipt["scale"]:
        require(len(row["issue_ids"]) == 11 and median(row["samples_ms"]) == row["p50_ms"],
                "Unexpected scale measurement")
        expected.append((f"{row['pods']:,} pods · {row['services']:,} Services", [display(row["p50_ms"])]))
    require(all(value in evidence for _, values in expected for value in values),
            "The benchmark report is missing a chart value")
    require(len(chart) == len(expected), "Missing comparison rows")
    for actual, target in zip(chart, expected):
        require(actual == target, f"Chart disagrees with benchmark report: {actual}, expected {target}")

    times = listings["500 pods · raw API"]
    sonar = html.split('data-scene="sonar"', 1)[1].split("</article>", 1)[0]
    require(re.findall(r"(\d+\.\d+) ms", sonar) == times * 2, "Timing labels disagree with benchmark report")
    verify_sonar(js, times)
    raw, mcp = context["Compose stack crash"][::-1]
    payload = re.search(r"const payloadTokens = \{ raw: (\d+), mcp: (\d+) \}", js)
    cargo = html.split('data-scene="cargo"', 1)[1].split("</article>", 1)[0]
    require(payload and list(payload.groups()) == [v.replace(",", "") for v in (raw, mcp)]
            and re.findall(r"([\d,]+) tokens", cargo.split("</canvas>", 1)[0]) == [raw, mcp]
            and re.findall(r"\b\d+,\d{3}\b", cargo.split("</canvas>", 1)[1]) == [mcp, raw],
            "Cargo comparison disagrees with Compose token counts")
    require('"Raw API · 4 calls"' in js and '"MCP · 1 call"' in js, "Incorrect Compose call counts")
    verify_hulls(js, html, disk, memory)

    def reduction(pair):
        small, large = (float(n.replace(",", "")) for n in pair)
        return f"{100 * (1 - small / large):.1f}%"

    scale = receipt["scale"][-1]["p50_ms"]
    featured = re.findall(r"<strong>([\d.,%]+)", html)
    require(featured == [reduction([disk["Harpoon"], disk["Podman Desktop"]]), times[0],
                         reduction(context["Compose stack crash"]), "1", disk["Harpoon"], mcp,
                         live["warm"], f"{scale:.1f}"],
            "Headline metrics disagree with the measured values")
    session = receipt["session"]
    require(session["before"]["fds"] == session["after"]["fds"] and
            all(value in html for value in (f'{session["calls"]:,} consecutive MCP calls',
                f'{session["errors"]} errors', f'{display(session["p50_ms"])} ms median',
                f'{session["after"]["fds"]} open FDs', f'{display(session["after"]["hwm_kib"] / 1024)} MiB peak RSS',
                f'{receipt["idle"]["one_core_pct"]}% idle CPU')), "Missing session measurements")


def verify_benchmarks(page, html, css, js):
    evidence = (ROOT.parent / "docs/BENCHMARKS.md").read_text(encoding="utf-8")
    for number in re.findall(r"(?<![\w.])\d[\d,]*\.\d{2}(?![\w.])", " ".join(page.text)):
        require(number in evidence, f"Value missing from benchmark report: {number}")
    notes = html.split('id="benchmarks"', 1)[1].split("<details>", 1)[1].split("</details>", 1)[0]
    require("<summary>Benchmark methodology</summary>" in notes, "Missing benchmark methodology label")
    require(len(" ".join(Page(notes).text).split()) <= 150, "Keep benchmark notes concise")
    for token in ("Ryzen 7 9800X3D", "WSL2", "medians", "paired runs", "fewest bytes", "proxy startup",
                  "Local fixtures", "one idle process-tree PSS snapshot",
                  "software rendering", "system libraries", "TLS and etcd", "50 pods"):
        require(token in notes, f"Missing benchmark disclosure: {token}")

    require(html.count("lower is better") == 4, "Missing benchmark units")

    require("var(--value, var(--max)) / var(--max)" in css and
            not re.search(r"scaleX\(\s*0\s*\)|\.pending\b", css),
            "Chart bars must be proportional and visible immediately")
    require(len(page.tags["dd"]) == 29 and len(page.tags["dl"]) == 5,
            "Expected nine paired comparisons and eleven footprint and scale measurements")
    chart = []
    for attr, group in re.findall(r"<dl([^>]*)>(.*?)</dl>", html, re.S):
        rows = re.findall(r"<div([^>]*)>(.*?)</div>", group)
        readings = []
        scale = re.search(r"--max:([\d.]+)", attr)
        single = 'class="single"' in attr
        if "Compose stack crash" in group:
            require(scale, "Token counts must use one shared scale")
        elif not single:
            require("each pair scaled to the slower command" in html, "Disclose the per-row scale for pod listings")
        for style, row in rows:
            baseline = scale or re.search(r"--max:([\d.]+)", style)
            require(baseline, f"Missing chart scale: {row}")
            limit = float(baseline[1])
            cells = re.findall(r'<dd(?: style="--value:([\d.]+)")?>([\d,.]+)</dd>', row)
            require(len(cells) == (1 if single else 2), f"Missing bar value: {row}")
            label = re.search(r"<dt>(.*?)</dt>", row)[1]
            native = label.startswith("Harpoon") or label.endswith("Services")
            require(not single or ('class="native"' in style) == native,
                    f"Incorrect chart series: {label}")
            chart.append((label, [text for _, text in cells]))
            for value, text in cells:
                number = float(text.replace(",", ""))
                require(number == float(value or limit) and 0 < number <= limit,
                        f"Chart bar disagrees with label or benchmark: {text}")
                readings.append(number)
            if not scale:
                require(max(readings[-2:]) == limit, "Scale each pair to its largest value")
        if scale:
            require(readings and max(readings) == float(scale[1]),
                    "Scale bars to the largest in their group")

    verify_measurements(evidence, chart, js, html)


def verify_publication(binary):
    config = json.loads((ROOT.parent / "wrangler.json").read_text(encoding="utf-8"))
    require((ROOT.parent / config["assets"]["directory"]).resolve() == ROOT
            and config["routes"] == [{"pattern": urlsplit(ORIGIN).hostname, "custom_domain": True}],
            "The deployment must publish only the site at its canonical host")
    readme = (ROOT.parent / "README.md").read_text(encoding="utf-8")
    require(f"```sh\n{BREW_INSTALL}\n```" in readme and "`brew upgrade harpoon`" in readme,
            "Missing Homebrew instructions in README")
    for path in ("/", "/docs/"):
        require(f"]({ORIGIN}{path})" in readme, f"Missing README link to {path}")
    for ref in re.findall(r"\]\(([^)]+)\)", readme):
        if not urlsplit(ref).scheme and not ref.startswith("#"):
            require((ROOT.parent / ref).exists(), f"Broken README link to {ref}")
    if binary:
        logs = subprocess.check_output([binary, "--demo", "logs", "--stack", "shop", "--errors"],
                                       text=True, timeout=10)
        require(f"```text\n{logs.rstrip()}\n```" in readme, "Stale Compose log example in README")


def verify_guide(guide, source, binary):
    require(RELEASES in guide.refs and "../" in guide.refs and "../app.js" in guide.refs
            and "../styles.css" in guide.refs and "theme" in guide.ids, "Missing guide navigation or shared controls")
    require([section.get("id") for section in guide.tags["section"]] == ["desktop", "cli", "mcp"]
            and len(" ".join(guide.text).split()) <= 300, "Keep the guide to a short getting started page")
    require([s["src"] for s in guide.tags["script"] if "src" in s] == ["../app.js"]
            and "../home.css" not in guide.refs, "Keep guide assets independent")
    release = (ROOT.parent / ".github/workflows/release.yml").read_text(encoding="utf-8")
    for platform in re.findall(r"\bhost: ([\w-]+)", release):
        require(platform + ".tar.gz" in source, f"Missing archive for {platform}")
    require(source.count(BREW_COPY) == 1 and "<code>brew upgrade harpoon</code>" in source
            and "<code>./harpoon</code>" in source, "Missing Homebrew or manual install instructions")
    commands = re.findall(r"<code>(harpoon\b[^<]*)</code>", source)
    require("harpoon" in commands and "harpoon --k8s" in commands and "--demo" not in source,
            "Guide must show both launch commands for live workloads")
    match = re.search(r"<pre><code>(\{.*?\})</code></pre>", source, re.S)
    require(match, "Missing MCP configuration example")
    config = json.loads(match[1])
    require(config["mcpServers"] == {
        "harpoon-docker": {"command": "/path/to/harpoon", "args": ["mcp"]},
        "harpoon-k8s": {"command": "/path/to/harpoon", "args": ["--k8s", "-n", "default", "mcp"]},
    }, "Incorrect MCP server configuration")
    if binary:
        version = subprocess.check_output([binary, "--version"], text=True, timeout=5).split()[1]
        require("v" + version.rsplit(".", 1)[0] in source, "The guide targets a different release")
        for server in config["mcpServers"].values():
            check_tool(binary, server["args"], {"name": "list_workloads", "arguments": {}}, [])
        for group in commands:
            for command in group.splitlines():
                args = command.split()[1:]
                if args in ([], ["--k8s"]):
                    continue
                verifying = "verify" in args
                if verifying:
                    args.extend(["--timeout", "1"])
                test = subprocess.run([binary, "--demo", *args], capture_output=True, text=True, timeout=10)
                require(test.returncode == int(verifying) and test.stdout and
                        (not verifying or "[UNSETTLED]" in test.stdout), f"Guide command failed: {command}")


def verify_lighthouse(url):
    cli = shutil.which("lighthouse")
    require(cli and urlsplit(url).scheme in {"http", "https"}, "Use a served URL and install Lighthouse on PATH")
    failures = []
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "report.json"
        for route in ("", "docs/"):
            for mode in ("mobile", "desktop"):
                target = f"{url.rstrip('/')}/{route}"
                options = ["--preset=desktop"] if mode == "desktop" else []
                subprocess.run([cli, target, "--quiet", "--chrome-flags=--headless=new --no-first-run --disable-extensions",
                                "--output=json", f"--output-path={path}", *options], check=True, timeout=150)
                report = json.loads(path.read_text(encoding="utf-8"))
                scores = {k: round(v["score"] * 100) for k, v in report["categories"].items()}
                print(target, mode, scores, flush=True)
                require({"performance", "accessibility", "best-practices", "seo"} <= scores.keys(),
                        "Incomplete Lighthouse report")
                for key, value in scores.items():
                    if value == 100:
                        continue
                    audits = [report["audits"][ref["id"]] for ref in report["categories"][key]["auditRefs"]
                              if ref["weight"]]
                    missed = [f"{a['id']} {a.get('displayValue', '')}".strip() for a in audits
                              if a["score"] is not None and a["score"] < 1]
                    failures.append(f"{mode} {target} {key} {value} ({', '.join(missed)})")
    require(not failures, "Lighthouse scores below 100:\n" + "\n".join(failures))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", type=Path, help="Check CLI and MCP examples against a built Harpoon binary")
    parser.add_argument("--lighthouse", metavar="URL", help="Audit both pages on mobile and desktop")
    args = parser.parse_args()
    files = {path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
             for path in ROOT.rglob("*") if path.suffix in {".html", ".js", ".css", ".svg"}}
    for name, source in files.items():
        check_source(name, source)
    html = files["index.html"]
    pages = {name: Page(source) for name, source in files.items() if name.endswith(".html")}
    page = pages["index.html"]
    verify_assets(pages, files)
    verify_budget("index.html", Page(re.sub(r"<noscript>.*?</noscript>", "", html, flags=re.S)), 165_000)
    verify_budget("docs/index.html", pages["docs/index.html"], 70_000)
    verify_publication(args.bin)
    verify_guide(pages["docs/index.html"], files["docs/index.html"], args.bin)
    verify_scenes(page, files)
    verify_page(page, html, files["app.js"], args.bin)
    css = files["styles.css"] + files["home.css"]
    verify_series(css)
    verify_benchmarks(page, html, css, files["canvases.js"])
    print("Verified both pages, links, release archives, MCP config, local assets, palette, animations and examples.")
    print("Verified three screenshots, red/gray series, 29 bar values, headline metrics and disclosures.")
    print("JavaScript syntax checked." if shutil.which("node") else "Node unavailable. Skipped syntax check.")
    if args.lighthouse:
        verify_lighthouse(args.lighthouse)


if __name__ == "__main__":
    main()
