"""The repo as the installer and CI see it: nothing personal is shipped, no leftovers, no hover tooltips in the web
app, the shared core is plain JavaScript, every web plugin has its page, the one Herdr mod parses, the version is the
same everywhere it's stated, and every shell script parses."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda *p: os.path.join(ROOT, *p)
# What ships (bin/ouroboros share_items) and what it's built from
SHIPPED = ("mods", "bin", "hooks", "herdr", "templates", "archetypes", "service", "core", "web/src", "web/plugins", "web/shared")


def text_files():
    for top in SHIPPED:
        for d, dirs, files in os.walk(J(top)):
            dirs[:] = [x for x in dirs if x not in ("__pycache__", "node_modules")]
            for f in files:
                if not f.endswith((".svg", ".png", ".pyc", ".woff2", ".ico")):
                    yield os.path.join(d, f)


class Repo(unittest.TestCase):
    def test_readme_stands_on_its_own(self):
        with open(J("README.md")) as f:
            readme = f.read()
        footer = "Built on [Shepherdr](https://github.com/eliasstravik/shepherdr)."
        self.assertTrue(readme.rstrip().endswith(footer))
        self.assertNotIn("shepherdr", readme.rstrip()[:-len(footer)].lower())
        self.assertNotIn("snakeherdr", readme.lower())
        self.assertNotRegex(readme.lower(), r"\bfork\b|\bupstream\b|/users/|~/")
        self.assertIn("## Where it's heading", readme)

    def test_docs_stand_on_their_own(self):
        """Ouroboros is its own project, not a fork tracking another: no fork framing or codename in its docs, and no
        tooling for merging another project's releases."""
        for rel in ["CLAUDE.md", "AGENTS.md"] + ["docs/" + d for d in sorted(os.listdir(J("docs"))) if d.endswith(".md")]:
            with open(J(rel), encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    self.assertNotRegex(line.lower(), r"\bupstream\b|\b(this|the) fork\b|\bfork of\b|snakeherdr",
                                        f"{rel}:{n}")
        for gone in ("bin/rename-upstream", ".claude/hooks/upstream-checkin.sh"):
            self.assertFalse(os.path.exists(J(gone)), gone)

    def test_the_window_is_gone(self):
        """3.2 is one web app: no layout, no window mods, no keys of Ouroboros's own, no shared-module copies, no
        add-on or feature manifest, no herdr.dev listing. Of mods/, only the helpers that keep their 3.1 paths stay
        (ouroboros-task, ouroboros-artifact), and of lib/ only the marker 3.1's `ouroboros update` looks for."""
        for gone in ("layouts", "keys.json", "guard", "RECIPE.md", "preview.png", "scripts/parity.py", "lib/COPIES",
                     "lib/features.json", "lib/ui.js", "web/viewer"):
            self.assertFalse(os.path.exists(J(gone)), gone)
        self.assertEqual(sorted(os.listdir(J("mods"))), ["artifacts", "tasks"])
        self.assertTrue(os.path.isfile(J("mods", "tasks", "bin", "ouroboros-task")))
        self.assertTrue(os.path.isfile(J("mods", "artifacts", "bin", "ouroboros-artifact")))
        self.assertTrue(os.path.isfile(J("mods", "artifacts", "ARTIFACTS.md")))
        self.assertEqual(sorted(os.listdir(J("lib"))), ["addons.json"])
        for f in ("ask-hook.sh", "ask-end.py", "session-note.sh"):
            self.assertTrue(os.path.isfile(J("hooks", f)), f)

    def test_the_one_herdr_mod(self):
        """herdr/open-ouroboros is all Ouroboros puts in the Herdr app: a popup opened by a key (place none, an
        overlay), one button that opens the web app's link, nothing imported from outside its folder, and it parses."""
        self.assertEqual(sorted(os.listdir(J("herdr"))), ["open-ouroboros", "window-notice"])
        self.assertEqual(sorted(os.listdir(J("herdr", "open-ouroboros"))), ["main.js", "mod.json"])
        mod = json.load(open(J("herdr", "open-ouroboros", "mod.json")))
        self.assertEqual(mod["place"], "none")
        self.assertEqual(mod["title"], "Ouroboros")
        self.assertEqual(mod["overlay"]["kind"], "popup")
        src = open(J("herdr", "open-ouroboros", "main.js"), encoding="utf-8").read()
        specs = re.findall(r"""from\s+["']([^"']+)["']""", src)
        self.assertTrue(specs)
        for spec in specs:
            self.assertIn(spec, ("herdr", "gpui-kit", "gpui-base"), f"herdr/open-ouroboros/main.js imports {spec}")
        self.assertEqual(src.count(".on_click("), 1, "one button")
        self.assertEqual(src.count('"Open Ouroboros"'), 1)
        self.assertIn("cx.open_url(this.link)", src)
        self.assertIn("web.json", src)
        self.assertNotIn(".tooltip(", src)
        # the key the installer merges opens this mod, by the name it installs it under
        text = open(J("bin", "ouroboros")).read()
        self.assertIn('BUTTON = "open-ouroboros"', text)
        self.assertIn('KEY = ("global", "ctrl-shift-o", f"mod.open:{BUTTON}")', text)
        if shutil.which("node"):
            with open(J("herdr", "open-ouroboros", "main.js"), "rb") as f:
                p = subprocess.run(["node", "--input-type=module", "--check"], stdin=f, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_the_window_notice(self):
        """herdr/window-notice (SHEP-355) goes in the place of each of 3.1's window views: self-contained, place none, one
        button that opens the web app's link (at the space a Guide tab names), never a tooltip, and it parses."""
        top = J("herdr", "window-notice")
        self.assertEqual(sorted(os.listdir(top)), ["blank.js", "full.js", "mod.json", "notice.js"])
        self.assertEqual(json.load(open(os.path.join(top, "mod.json"))), {"place": "none", "title": "Ouroboros"})
        for f in ("blank.js", "full.js", "notice.js"):
            src = open(os.path.join(top, f), encoding="utf-8").read()
            for spec in re.findall(r"""from\s+["']([^"']+)["']""", src):
                self.assertIn(spec, ("herdr", "gpui-kit", "gpui-base", "./notice.js"), f"{f} imports {spec}")
            self.assertNotIn(".tooltip(", src)
            if shutil.which("node"):
                p = subprocess.run(["node", "--input-type=module", "--check"], input=src, capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, f + p.stderr)
        src = open(os.path.join(top, "notice.js"), encoding="utf-8").read()
        self.assertIn("Ouroboros 3.1's window views, retired", src[:200], "bin/ouroboros's is_notice() knows a notice by it")
        self.assertIn("Ouroboros 3.1's window views, retired", open(J("bin", "ouroboros")).read())
        self.assertEqual(src.count(".on_click("), 1, "one button")
        self.assertIn("web.json", src)
        if not shutil.which("node"):
            return
        # its link logic, with Herdr's modules stood in for
        body = re.sub(r"^import .*$", "", src, flags=re.M)
        stub = ("const div = () => 0, v_flex = () => 0, h_flex = () => 0, exec = async () => ({}), theme = () => ({}), "
                "props = () => ({}), shared = () => null; class View {}\n")
        test = """
const out = {
  link: linkOf('{"link":"https://box.example.ts.net/ouroboros/"}'), none: linkOf("not json"), plain: linkOf('{"link":"file:///x"}'),
  at: linkAt("https://box.example.ts.net/ouroboros/", { space: "spa1b2" }),
  remote: linkAt("https://box.example.ts.net/ouroboros/?x=1", { space: "vm/sp1" }),
  bad: linkAt("https://box.example.ts.net/ouroboros/", { space: "a b<script>" }),
  nolink: linkAt(null, { space: "sp1" }), words: WORDS.title };
console.log(JSON.stringify(out));"""
        p = subprocess.run(["node", "--input-type=module", "-e", stub + body + test], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {
            "link": "https://box.example.ts.net/ouroboros/", "none": None, "plain": None,
            "at": "https://box.example.ts.net/ouroboros/?place=spa1b2",
            "remote": "https://box.example.ts.net/ouroboros/?x=1&place=vm%2Fsp1",
            "bad": "https://box.example.ts.net/ouroboros/", "nolink": None, "words": "Ouroboros now lives in the web app"})

    def test_every_plugin_has_its_page(self):
        """web/plugins.json lists the web app's plugins; each is a folder with its client.tsx."""
        plugins = json.load(open(J("web", "plugins.json")))["plugins"]
        self.assertTrue(plugins)
        self.assertEqual(len(plugins), len(set(plugins)), "a plugin is listed twice in web/plugins.json")
        for name in plugins:
            self.assertTrue(os.path.isfile(J("web", "plugins", name, "client.tsx")), f"web/plugins/{name}/client.tsx")

    def test_the_build_is_the_one_web_app(self):
        """package.json builds the web app only (3.1's recipe viewer is gone), plus ouroboros-mcp's one file beside it (MCP
        Apps on other machines: ouroboros-task machines sync ships web/dist/ouroboros-mcp.mjs), and what the web app no longer
        uses isn't installed."""
        pkg = json.load(open(J("package.json")))
        self.assertEqual(pkg["scripts"]["build"], "vite build --config web/vite.config.ts"
                         " && bun build service/mcp/cli.ts --target=node --outfile web/dist/ouroboros-mcp.mjs")
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        for gone in ("tailwindcss", "@tailwindcss/vite", "@heroicons/react", "clsx"):
            self.assertNotIn(gone, deps)
        for kept in ("@novnc/novnc", "@xterm/xterm", "marked", "dompurify", "inter-ui", "react"):
            self.assertIn(kept, deps)

    def test_nothing_personal(self):
        # Shepherdr's public repo name is fine (the README's credit line); the account elsewhere isn't.
        names = r"eliasstravik(?!/shepherdr\b)|prospecterra|thekiln|vm-stravik|skills-me"
        bad = re.compile(r"/home/\w|/Users/\w|\.ts\.net|" + names)
        in_tests = re.compile(names)   # a test may name a made-up home folder or tailnet host (never shipped), but nobody real
        for p in text_files():
            pat = in_tests if re.search(r"\.test\.(ts|tsx|js)$", p) else bad
            with open(p, encoding="utf-8", errors="replace") as f:
                for n, line in enumerate(f, 1):
                    self.assertIsNone(pat.search(line), f"{os.path.relpath(p, ROOT)}:{n}: {line.strip()[:120]}")

    # A `title` on a page element is a hover popup; on a component it is a prop (a heading's words), and whatever
    # element the component puts it on is checked where it's written. An iframe's is its name for screen readers.
    TITLE_OK = {"iframe"}

    def test_no_hover_tooltips(self):
        """Nothing pops up on hover (SHEP-25): no `title=` tooltip in the web app. An icon-only control says its words
        with `aria-label` instead. The one exception is a setting's ⓘ (settings.tsx Tip, OURO-80), which a phone can
        tap and a keyboard reach: no other `role="tooltip"`."""
        found = []
        for top in ("web/src", "web/plugins"):
            for d, _, files in os.walk(J(top)):
                for f in files:
                    if not f.endswith((".tsx", ".ts", ".html")):
                        continue
                    p = os.path.join(d, f)
                    with open(p, encoding="utf-8") as fh:
                        src = fh.read()
                    rel = os.path.relpath(p, ROOT)
                    for m in re.finditer(r"role=[\"']tooltip", src):
                        if rel != os.path.join("web", "src", "settings.tsx") or src.count("role=\"tooltip\"") != 1:
                            found.append(f"{rel}:{src.count(chr(10), 0, m.start()) + 1}: a tooltip other than settings.tsx's Tip")
                    for m in re.finditer(r"(?<![\w.-])title=", src):
                        # the tag it sits on: the last one still open (a <TaskDot /> in an earlier prop is closed)
                        tags = []
                        for t in re.finditer(r"<([A-Za-z][\w.]*)|/>|</[\w.]*>", src[:m.start()]):
                            if t.group(1):
                                tags.append(t.group(1))
                            elif tags:
                                tags.pop()
                        tag = tags[-1] if tags else "?"
                        if tag[:1].islower() and tag not in self.TITLE_OK:
                            found.append(f"{rel}:{src.count(chr(10), 0, m.start()) + 1}: title= on <{tag}>")
                    for m in re.finditer(r"setAttribute\(\s*['\"]title['\"]|\.title\s*=(?!=)", src):
                        if not src[max(0, m.start() - 8):m.start()].endswith("document"):
                            found.append(f"{rel}:{src.count(chr(10), 0, m.start()) + 1}: sets a title")
        self.assertFalse(found, "hover tooltips (use aria-label, or show the words):\n" + "\n".join(found))

    def test_text_boxes_show_focus_quietly(self):
        """No square outline around a text box on focus (SHEP-300: a phone drew one inside the rounded composer).
        Text fields drop the global outline; their box shows focus instead."""
        with open(J("web/src/ds.css"), encoding="utf-8") as fh:
            css = fh.read()
        for tag in ("input", "textarea"):
            self.assertRegex(css, r"(?m)^[^{\n]*(?<![\w.-])" + tag + r":focus-visible[^{\n]*\{outline:0\}",
                             f"{tag} still gets the global focus outline")
        self.assertIn(".cbox:focus-within{", css)
        self.assertIn(".inp:focus{", css)

    def test_task_ring_colours(self):
        """A working task's ring is the app's own yellow, not blue (SHEP-351); Needs you moved to red so the two never
        share a colour, and a status word coloured c-red has a rule behind it."""
        with open(J("web/src/ds.css"), encoding="utf-8") as fh:
            css = fh.read()
        self.assertRegex(css, r"\.tring\{[^}]*color:var\(--amber\)")
        self.assertIn(".tring.t-ask{color:var(--red)}", css)
        self.assertIn(".c-working{color:var(--amber)}", css)
        self.assertIn(".c-red{color:var(--red)}", css)
        self.assertNotRegex(css, r"\.tring[^{]*\{[^}]*var\(--blue\)")

    def test_no_tap_flash(self):
        """No browser box on a press (SHEP-303: Android Chrome flashed blue over every button). The page root turns
        the tap highlight off for everything under it, keyboard focus rings stay, and nothing turns it back on."""
        with open(J("web/src/ds.css"), encoding="utf-8") as fh:
            css = fh.read()
        self.assertRegex(css, r"(?<![\w.-])html\{[^}]*-webkit-tap-highlight-color:transparent")
        self.assertIn(":focus-visible{outline:2px solid var(--fg)", css)
        found = []
        for root, _, files in os.walk(J("web")):
            if "node_modules" in root or os.sep + "dist" in root:
                continue
            for f in files:
                if f.endswith((".css", ".tsx", ".ts", ".html")):
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        src = fh.read()
                    for m in re.finditer(r"tap-?highlight-?color[\"']?\s*:\s*([^;}\n]+)", src, re.I):
                        if "transparent" not in m.group(1) and "rgba(0,0,0,0)" not in m.group(1).replace(" ", ""):
                            found.append(f"{os.path.relpath(os.path.join(root, f), J('.'))}: {m.group(0)}")
        self.assertFalse(found, "a tap highlight turned back on:\n" + "\n".join(found))

    def test_the_canvas_from_the_first_paint(self):
        """SHEP-311: the page's root, the browser's bar and the installed app's window are the canvas in each theme from
        the first paint: a phone shows them where the page hasn't drawn yet (the keyboard sliding up, under the gesture
        bar), so white in dark was a flash and a white strip."""
        css = open(J("web/src/ds.css")).read()
        light = re.search(r":root\{color-scheme:light;--canvas:(#[0-9a-f]+);", css)
        dark = re.search(r':root\[data-theme="dark"\]\{color-scheme:dark;--canvas:(#[0-9a-f]+);', css)
        night = re.search(r':root\[data-theme="night"\]\{color-scheme:dark;--canvas:(#[0-9a-f]+);', css)
        self.assertTrue(light and dark and night, "ds.css sets color-scheme with --canvas for light, dark and night")
        self.assertIn('@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--canvas:' + dark[1] + ";", css)
        self.assertIn("html{background:var(--canvas);", css)
        full = lambda c: "#" + "".join(ch * 2 for ch in c[1:]) if len(c) == 4 else c
        L, D, N = full(light[1]), full(dark[1]), full(night[1])
        # Night (#1505) is true black for OLED: the page, the bars and the installed app's window alike
        self.assertEqual(N, "#000000")
        html = open(J("web/index.html")).read()
        head = html[: html.index("</head>")]
        style = head[head.index("<style>") : head.index("</style>")]
        self.assertLess(head.index("<style>"), head.index("<script"), "the canvas comes before any script")
        self.assertIn("html{color-scheme:light;background:%s}" % L, style)
        self.assertIn('html:not([data-theme="light"]){color-scheme:dark;background:%s}' % D, style)
        self.assertIn('html[data-theme="night"]{color-scheme:dark;background:%s}' % N, style)
        self.assertIn('html[data-theme="dark"]{color-scheme:dark;background:%s}' % D, style)
        self.assertIn('<meta name="color-scheme" content="light dark" />', head)
        # SHEP-341: the browser's bar is right with no script, by media, and the script sets every one of them
        self.assertIn('<meta name="theme-color" media="(prefers-color-scheme: light)" content="%s" />' % L, head)
        self.assertIn('<meta name="theme-color" media="(prefers-color-scheme: dark)" content="%s" />' % D, head)
        self.assertEqual(head.count('name="theme-color"'), 2)
        self.assertIn("querySelectorAll('meta[name=theme-color]')", head)
        self.assertIn("night ? '%s' : dark ? '%s' : '%s'" % (N, D, L), head)
        self.assertIn("interactive-widget=resizes-content", head)
        self.assertIn("viewport-fit=cover", head)
        prefs = open(J("web/src/prefs.ts")).read()
        self.assertIn("const BAR = { light: '%s', dark: '%s', night: '%s' }" % (L, D, N), prefs)
        self.assertIn("bar.content = BAR[look()]", prefs)
        self.assertIn("querySelectorAll<HTMLMetaElement>('meta[name=theme-color]')", prefs)
        # SHEP-341: the manifest linked with no script is dark, the app's own: an installed Android app keeps the one
        # it was installed with and paints the window under the gesture bar in its background_color (the white strip
        # of 3.2.2, whose default manifest was white). Light swaps in manifest-light. The same URL stays dark, so an
        # app installed from it sees the new colours at its next manifest check and Chrome updates it.
        self.assertIn('<link rel="manifest" href="manifest.webmanifest"', head)
        self.assertIn("const MANIFEST = { light: 'manifest-light.webmanifest', dark: 'manifest.webmanifest', night: 'manifest-night.webmanifest' }", prefs)
        self.assertIn("if (!dark || night) document.querySelector('link[rel=manifest]').setAttribute('href', night ? 'manifest-night.webmanifest' : 'manifest-light.webmanifest')", head)
        md = json.load(open(J("web/public/manifest.webmanifest")))
        ml = json.load(open(J("web/public/manifest-light.webmanifest")))
        mn = json.load(open(J("web/public/manifest-night.webmanifest")))
        self.assertEqual((mn["background_color"], mn["theme_color"]), (N, N))
        # 3.2.2's dark one, still linked by a page loaded before this: the same as the default
        self.assertEqual(json.load(open(J("web/public/manifest-dark.webmanifest"))), md)
        self.assertEqual((ml["background_color"], ml["theme_color"]), (L, L))
        self.assertEqual((md["background_color"], md["theme_color"]), (D, D))
        # the same app in either (the same id: a new id would install a second app): only the colours differ
        self.assertEqual(md["id"], "./")
        for k in ("background_color", "theme_color"):
            ml.pop(k), md.pop(k), mn.pop(k)
        self.assertEqual(ml, md)
        self.assertEqual(mn, md)
        # the bottom under the gesture bar: the phone's bottom bar runs under it, and without that bar (a tablet, an
        # unfolded phone) the layout keeps the inset clear, painted by the page's canvas
        self.assertIn(".bar{padding-bottom:calc(12px + env(safe-area-inset-bottom))}", css)
        styles = open(J("web/src/styles.css")).read()
        self.assertIn(".app:not(.phone) .device{padding-bottom:env(safe-area-inset-bottom)}", styles)

    def test_no_component_made_inside_a_dialog(self):
        """A dialog with fields is opened with openForm (SHEP-308): a component made inside openDialog's render is a
        new one at each redraw of the app, so its fields are swapped for new ones and the one being typed in loses
        its focus (on a phone the keyboard opening redraws the app, so it closed at once)."""
        found = []
        for top in ("web/src", "web/plugins"):
            for d, _, files in os.walk(J(top)):
                for f in files:
                    if not f.endswith(".tsx"):
                        continue
                    p = os.path.join(d, f)
                    with open(p, encoding="utf-8") as fh:
                        src = fh.read()
                    for m in re.finditer(r"openDialog\(\s*\(\w*\)\s*=>\s*\{(?:(?!\n  \S).)*?\b(?:const|function) [A-Z]\w*\s*(?:=|\()", src, re.S):
                        found.append(f"{os.path.relpath(p, ROOT)}:{src.count(chr(10), 0, m.start()) + 1}")
        self.assertFalse(found, "a component made inside openDialog's render (use openForm):\n" + "\n".join(found))

    def test_no_old_herdr_names_of_ours(self):
        """3.2.27: Ouroboros's own tools, tags, labels, variables and folders say ouroboros-, never herdr- (Herdr's name:
        herdr-core, the Herdr app and herdr.dev keep theirs). The old names stay only where old things are read or moved:
        the rename itself (rename.py), the reader of old session logs (core/legacy-names.js), the changelog, an old
        installer kept as a test fixture, the tests of those, and a line that says "old name on purpose"."""
        import sys
        sys.path.insert(0, J("mods", "tasks", "bin"))
        from ouroboros_task.rename import old_in
        allowed = {"mods/tasks/bin/ouroboros_task/rename.py", "core/legacy-names.js", "CHANGELOG.md", "test/test_rename.py",
                   "test/home_guard.py", "core/legacy-names.test.js", "test/test_repo.py", "docs/upgrading.md",
                   "docs/agents-and-terms.md"}
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, stdout=subprocess.PIPE, universal_newlines=True).stdout.split()
        bad = []
        for rel in files:
            if rel in allowed or rel.startswith("test/fixtures/") or not os.path.isfile(J(rel)):
                continue
            try:
                with open(J(rel), encoding="utf-8") as f:
                    lines = f.read().split("\n")
            except UnicodeDecodeError:
                continue
            # a "\\n" or "\\t" written in a string hides the word's start from \\b: read it as a space
            bad += [f"{rel}:{i + 1}: {line.strip()[:120]}" for i, line in enumerate(lines) if old_in(re.sub(r"\\[nt]", " ", line), code=True)
                    and "old name on purpose" not in line]
        self.assertEqual(bad, [], "old herdr- names of ours: rename them to ouroboros- (rename.py moves machines over)")

    def test_no_leftovers(self):
        for p in text_files():
            name = os.path.basename(p)
            self.assertNotRegex(name, r"\.bak|\.orig$|\.new$|^zz-", os.path.relpath(p, ROOT))

    def test_core_is_plain(self):
        """core/ runs in the service and the browser: no Herdr, GPUI, Node or Bun imports."""
        for f in os.listdir(J("core")):
            if f.endswith(".js") and not f.endswith(".test.js"):
                src = open(J("core", f), encoding="utf-8").read()
                for spec in re.findall(r'''from\s+["']([^"']+)["']''', src):
                    self.assertTrue(spec.startswith("./"), f"core/{f} imports {spec}")

    def test_service_spawns_in_its_session(self):
        """Every program the service starts lands in Ouroboros's own herdr-core session (SHEP-294): Bun.spawn and
        Bun.spawnSync only in service/spawn.ts (its helpers give each child an explicit env with HC_SESSION), and node's
        child_process only with an env of its own."""
        bad = []
        for d, dirs, files in os.walk(J("service")):
            dirs[:] = [x for x in dirs if x != "node_modules"]
            for f in files:
                path = os.path.join(d, f)
                rel = os.path.relpath(path, ROOT)
                if not f.endswith((".ts", ".js")) or re.search(r"\.test\.[tj]s$", f) or rel == "service/spawn.ts":
                    continue
                with open(path, encoding="utf-8") as fh:
                    # its code, not its comments
                    src = re.sub(r"/\*.*?\*/|(?<![:\"'`])//[^\n]*", "", fh.read(), flags=re.S)
                if re.search(r"\bBun\s*\.\s*(spawn|spawnSync\b|\$)", src):
                    bad.append(f"{rel}: Bun.spawn (use ./spawn.ts)")
                if re.search(r"""["'](node:)?child_process["']""", src):
                    for call in re.finditer(r"\b(spawn|spawnSync|exec|execSync|execFile|execFileSync|fork)\s*\(", src):
                        # the call's own line(s), up to its closing: an env of its own
                        tail = src[call.end():call.end() + 400].split("\n\n")[0]
                        if "env" not in tail.split(")\n")[0]:
                            bad.append(f"{rel}: {call.group(1)}( without env")
        self.assertEqual(bad, [])

    def test_every_chrome_skips_the_keychain(self):
        """Every Chrome Ouroboros (or its tests, or a note telling an agent how) starts itself gets --use-mock-keychain
        and --password-store=basic: without them a Mac asks for 'Chromium Safe Storage' in the keychain, again on every
        Deny. A launch line is one naming --user-data-dir, --headless=new or --remote-debugging-port; the flags (or
        ouroboros-browser's $NO_KEYCHAIN) must be in it or the lines around it (one argument list)."""
        launch = re.compile(r"--user-data-dir|--headless=new|--remote-debugging-port")
        files = list(text_files()) + [J("AGENTS.md")]
        for top in ("test", "docs", "web/demo"):
            for d, dirs, fs in os.walk(J(top)):
                dirs[:] = [x for x in dirs if x not in ("__pycache__", "node_modules")]
                files += [os.path.join(d, f) for f in fs if f.endswith((".py", ".ts", ".md", ".sh"))]
        found = 0
        for f in files:
            if os.path.abspath(f) == os.path.abspath(__file__):
                continue
            try:
                with open(f, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(lines):
                if not launch.search(line):
                    continue
                found += 1
                near = "\n".join(lines[max(0, i - 3):i + 4])
                ok = "$NO_KEYCHAIN" in near or ("--use-mock-keychain" in near and "--password-store=basic" in near)
                self.assertTrue(ok, f"{os.path.relpath(f, ROOT)}:{i + 1} starts Chrome without the keychain flags")
        self.assertGreaterEqual(found, 5, "the launch lines were found")
        browser = open(J("bin", "ouroboros-browser"), encoding="utf-8").read()
        self.assertIn('NO_KEYCHAIN="--use-mock-keychain --password-store=basic"', browser)

    def test_version_everywhere(self):
        v = re.search(r'^VERSION = "([^"]+)"', open(J("bin", "ouroboros")).read(), re.M).group(1)
        self.assertEqual(v, "3.2.33")
        self.assertEqual(json.load(open(J("package.json")))["version"], v)
        self.assertRegex(open(J("CHANGELOG.md")).read(), rf"(?m)^## {re.escape(v)}\b", "CHANGELOG's newest entry")
        self.assertEqual(re.search(r"(?m)^## (\d+\.\d+\.\d+)", open(J("CHANGELOG.md")).read()).group(1), v, "CHANGELOG's top heading")
        self.assertIn(v, open(J("README.md")).read())


if __name__ == "__main__":
    unittest.main()


def shell_scripts():
    """Every shipped shell script: install.sh and any file under the shipped folders whose first line runs sh or bash."""
    yield J("install.sh")
    for f in text_files():
        try:
            with open(f, encoding="utf-8") as fh:
                first = fh.readline()
        except (UnicodeDecodeError, OSError):
            continue
        if re.match(r"#!\s*(/usr/bin/env\s+)?(/bin/)?(ba)?sh\b", first):
            yield f



class ShippedArchetypes(unittest.TestCase):
    """archetypes/ is the one source of the shipped archetypes. ouroboros-task carries them inside its own code
    (shipped_archetypes.py, written by bin/sync-shared) so they reach every machine its one file goes to, and the
    installed folder carries the files as they are."""

    def test_the_copy_in_ouroboros_task_is_the_folder(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("shipped", J("mods", "tasks", "bin", "ouroboros_task", "shipped_archetypes.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        files = {}
        for f in sorted(os.listdir(J("archetypes"))):
            if f.endswith(".md"):
                with open(J("archetypes", f), encoding="utf-8") as fh:
                    files[f[:-3]] = fh.read()
        self.assertEqual(sorted(files), ["adversary", "dreamer", "dreamer-architect", "dreamer-cartographer", "dreamer-gardener",
                                         "dreamer-ouroboros", "dreamer-reassessor", "dreamer-router", "helper", "lead", "okeanos",
                                         "verifier", "writer"])
        self.assertEqual(mod.ARCHETYPES, files, "archetypes/ changed: run bin/sync-shared")
        r = subprocess.run([J("bin", "sync-shared"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_installed_folder_carries_them(self):
        from importlib.machinery import SourceFileLoader
        import importlib.util
        loader = SourceFileLoader("ouroboros_bin", J("bin", "ouroboros"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("ouroboros_bin", loader))
        loader.exec_module(mod)
        rels = {rel for _g, rel, _p in mod.share_items(ROOT)}
        for d, _, fs in os.walk(J("archetypes")):   # the shipped context rules in archetypes/rules/ too
            for f in fs:
                self.assertIn(f"{mod.SHARE}/{os.path.relpath(os.path.join(d, f), ROOT)}", rels)
        self.assertIn("archetypes", SHIPPED)


class ReleasedTemplates(unittest.TestCase):
    """templates/released.json holds the sha256 of every version of each role file Ouroboros has shipped: the installer
    takes a copy that matches one for unedited (the sync from another install writes released versions), so a copy the
    person edited is the only one it keeps."""

    def test_every_role_file_as_it_is_now_is_listed(self):
        with open(J("templates", "released.json")) as f:
            released = json.load(f)
        names = sorted(f for f in os.listdir(J("templates")) if f.endswith(".md"))
        self.assertEqual(sorted(released), names)
        for name in names:
            with open(J("templates", name), "rb") as f:
                sha = hashlib.sha256(f.read()).hexdigest()
            self.assertIn(sha, released[name], f"templates/{name} changed: add {sha} to the end of its list in templates/released.json")

    def test_what_ouroboros_task_writes_into_the_templates_folder_is_listed(self):
        """instructions() makes a missing role file from its defaults and replaces an unedited old default: whatever it
        writes, from a missing file and from every version Ouroboros has shipped, must count as unedited too."""
        import tempfile
        sys.path.insert(0, J("mods", "tasks", "bin"))
        sys.dont_write_bytecode = True
        try:
            from ouroboros_task import templates as t
        finally:
            sys.path.pop(0)
        with open(J("templates", "released.json")) as f:
            released = json.load(f)

        def history(name):
            log = subprocess.run(["git", "-C", ROOT, "log", "--format=%H", "--", f"templates/{name}"], capture_output=True, text=True)
            for h in log.stdout.split():
                p = subprocess.run(["git", "-C", ROOT, "show", f"{h}:templates/{name}"], capture_output=True, text=True)
                if p.returncode == 0:
                    yield p.stdout
        saved = t.TEMPLATES, t.OLD_INSTRUCTIONS
        in_git = subprocess.run(["git", "-C", ROOT, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True).stdout.strip() == "true"
        try:
            for role in ("worker", "reviewer"):
                starts = [None, *history(f"{role}.md")]
                self.assertGreater(len(starts), 1 if in_git else 0)
                unlisted = set()
                for start in starts:
                    t.TEMPLATES, t.OLD_INSTRUCTIONS = tempfile.mkdtemp(prefix="ouroboros-instr-"), tempfile.mkdtemp(prefix="ouroboros-instr-old-")
                    path = os.path.join(t.TEMPLATES, f"{role}.md")
                    if start is not None:
                        with open(path, "w") as f:
                            f.write(start)
                    t.instructions(role)
                    if os.path.exists(path):
                        with open(path) as f:
                            out = f.read()
                        if out != start and hashlib.sha256(out.encode()).hexdigest() not in released[f"{role}.md"]:
                            unlisted.add(hashlib.sha256(out.encode()).hexdigest())
                self.assertEqual(unlisted, set(), f"templates.instructions('{role}') writes texts templates/released.json lacks: add these sha256")
                # the person's own frontmatter (a command: of theirs, say) outlives it, over every shipped body
                for start in starts[1:]:
                    t.TEMPLATES, t.OLD_INSTRUCTIONS = tempfile.mkdtemp(prefix="ouroboros-instr-"), tempfile.mkdtemp(prefix="ouroboros-instr-old-")
                    path = os.path.join(t.TEMPLATES, f"{role}.md")
                    mine = re.sub(r"(?m)^command: .*$", "command: codex --model gpt-6", start, count=1)
                    with open(path, "w") as f:
                        f.write(mine)
                    t.instructions(role)
                    with open(path) as f:
                        self.assertIn("command: codex --model gpt-6\n", f.read(), f"{role}: a person's command: line was replaced")
                # and over every old default body, which is what makes instructions() swap a head at all (an old worker
                # default exists in no committed file: only here)
                olds = t.OLD_WORKERS if role == "worker" else [getattr(t, n) for n in dir(t) if n.startswith("REVIEWER_MD_BEFORE_")]
                self.assertGreater(len(olds), 1)
                heads = {t.FRONT.match(s).group(0) for s in starts[1:] if t.FRONT.match(s)} | {t.TEMPLATE_HEADS[role]}
                for head in heads:
                    for body in olds:
                        t.TEMPLATES, t.OLD_INSTRUCTIONS = tempfile.mkdtemp(prefix="ouroboros-instr-"), tempfile.mkdtemp(prefix="ouroboros-instr-old-")
                        path = os.path.join(t.TEMPLATES, f"{role}.md")
                        with open(path, "w") as f:
                            f.write(head.replace("command: claude", "command: codex --model gpt-6") + body)
                        t.instructions(role)
                        with open(path) as f:
                            self.assertIn("command: codex --model gpt-6\n", f.read(), f"{role}: an old default body cost the person's command: line")
                # and every frontmatter Ouroboros shipped is one instructions() may bring up to date
                for start in starts[1:]:
                    m = t.FRONT.match(start)
                    self.assertTrue(m is None or hashlib.sha256(m.group(0).encode()).hexdigest() in t.SHIPPED_HEADS[role], f"{role}: a shipped frontmatter is not in templates.SHIPPED_HEADS: {m.group(0)!r}")
                # what is not committed yet: today's head, and the template as it stands in the working tree
                now = [t.TEMPLATE_HEADS[role], t.FRONT.match(open(J("templates", f"{role}.md")).read()).group(0)]
                for h in now:
                    self.assertIn(hashlib.sha256(h.encode()).hexdigest(), t.SHIPPED_HEADS[role], f"{role}: today's frontmatter is not in templates.SHIPPED_HEADS: add its sha256")
        finally:
            t.TEMPLATES, t.OLD_INSTRUCTIONS = saved

    def test_a_role_file_with_a_byte_order_mark_keeps_the_persons_frontmatter(self):
        import tempfile
        sys.path.insert(0, J("mods", "tasks", "bin"))
        sys.dont_write_bytecode = True
        try:
            from ouroboros_task import templates as t
        finally:
            sys.path.pop(0)
        saved = t.TEMPLATES, t.OLD_INSTRUCTIONS
        try:
            t.TEMPLATES, t.OLD_INSTRUCTIONS = tempfile.mkdtemp(prefix="ouroboros-instr-"), tempfile.mkdtemp(prefix="ouroboros-instr-old-")
            path = os.path.join(t.TEMPLATES, "worker.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\ufeff" + t.TEMPLATE_HEADS["worker"].replace("command: claude", "command: codex") + t.WORKER_MD_BEFORE_NEWS)
            t.instructions("worker")
            with open(path, encoding="utf-8") as f:
                out = f.read()
            self.assertIn("command: codex\n", out)
            self.assertEqual(out.count("name: worker"), 1, "a second frontmatter was put above the person's")
            # no frontmatter after the mark: an unedited old default is still recognised, and the mark goes nowhere
            with open(path, "w", encoding="utf-8") as f:
                f.write("\ufeff" + t.WORKER_MD_BEFORE_NEWS)
            t.instructions("worker")
            with open(path, encoding="utf-8") as f:
                out = f.read()
            self.assertNotIn("\ufeff", out)
            self.assertEqual(out, t.TEMPLATE_HEADS["worker"] + t.WORKER_MD.strip() + "\n")
            # and the Guide's words start without it
            with open(os.path.join(t.TEMPLATES, "assistant.md"), "w", encoding="utf-8") as f:
                f.write("\ufeff---\nname: assistant\n---\nGuide words\n")
            self.assertEqual(t.guide_instructions(), "Guide words")
        finally:
            t.TEMPLATES, t.OLD_INSTRUCTIONS = saved

    def test_the_installer_carries_the_list(self):
        from importlib.machinery import SourceFileLoader
        import importlib.util
        loader = SourceFileLoader("ouroboros_bin_rel", J("bin", "ouroboros"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("ouroboros_bin_rel", loader))
        loader.exec_module(mod)
        self.assertIn("share", [g for g, rel, _ in mod.share_items(ROOT) if rel.endswith("templates/released.json")])


class DisplayNames(unittest.TestCase):
    """A space's long-lived agent is the Guide and the root chat is Okeanos, in everything a person reads or an
    agent is told. The ids stay (role `coordinator`, templates/assistant.md, assistantOf), and what people say today
    (assistant, everything) still resolves, but is never shown. Comment-only lines and CHANGELOG history are exempt."""
    COMMENT = re.compile(r"^\s*(//|#|\*|/\*)")
    # "Everything" as an English word, a notify level or a must-fix level: not the root chat
    GENERIC_EVERYTHING = re.compile(
        r"Everything (else|in this folder|recorded|the app shows|that goes into|stored|back to|it comes after|"
        r"Ouroboros runs|runs in|that needs)|Needs me, Everything or Off|\"minor\", \"Everything\"|everything shown instead|"
        r"may still say Everything|'Okeanos'?,? ?'?Everything|Okeanos Everything|words: 'Everything'")
    # Files whose old names are the point: the notify level, what migration shows of the old install, and the
    # design, whose Names table maps old to new
    EXEMPT = ("web/plugins/alerts/device.ts", "core/legacy-names.js", "mods/tasks/bin/ouroboros_task/rename.py",
              "core/grace.cases.json", "docs/ouroboros.md")

    def files(self):
        for f in list(text_files()) + [J("README.md")] + [J("docs", d) for d in sorted(os.listdir(J("docs")))
                                                         if d.endswith(".md")]:
            rel = os.path.relpath(f, ROOT)
            if rel in self.EXEMPT or ".test." in rel or "/demo/" in rel or not os.path.isfile(f):
                continue
            yield rel, f

    def test_no_assistant_or_everything_shown(self):
        bad = []
        for rel, f in self.files():
            try:
                with open(f, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
            except UnicodeDecodeError:
                continue
            for n, line in enumerate(lines, 1):
                if self.COMMENT.match(line):
                    continue
                if re.search(r"\bAssistants?\b", line) and "Assistant)$/" not in line:
                    bad.append(f"{rel}:{n}: Assistant -> Guide: {line.strip()[:100]}")
                if re.search(r"\bEverything\b", line) and not self.GENERIC_EVERYTHING.search(line):
                    bad.append(f"{rel}:{n}: Everything -> Okeanos: {line.strip()[:100]}")
        self.assertEqual(bad, [], "\n" + "\n".join(bad[:40]))


class NoTaskNumbers(unittest.TestCase):
    """SHEP-322: the person never sees or types a task number. The agents' instructions name a task by its title;
    its key (SHOP-2) is for commands only, and the prefix is nobody's to pick any more."""

    def read(self, name):
        with open(os.path.join(ROOT, "templates", name)) as f:
            return f.read()

    def test_the_assistant_names_tasks_by_title(self):
        a = self.read("assistant.md")
        for gone in ("PREFIX-n", "by its ID", "config --prefix", "The prefix is yours to pick", "by ID (", "PREFIX-An"):
            self.assertNotIn(gone, a)
        self.assertIn("name a task by its title, never by a key or a number", a)
        self.assertIn("Each `ouroboros-task` command takes a task by its title", a)
        self.assertIn("never write it in anything the person reads", a)
        self.assertIn("which wait, by title.", _read("archetypes", "rules", "task-start.md"))   # with `start` (T5)
        # the news it gets: the title in its words, the key only in the tag
        for line in re.findall(r"<ouroboros-news task=\"[A-Z]+-\d+\" event=\"[a-z-]+\">([^<]*)</ouroboros-news>", a):
            self.assertNotRegex(line, r"\b[A-Z]{2,}-\d+\b", line)
        # what it says to the person, in its examples, never holds a key
        for said in re.findall(r'\("([^"]+)"\)', a):
            self.assertNotRegex(said, r"\b[A-Z]{2,}-\d+\b", said)

    def test_review_is_a_clause_of_the_closing_line(self):
        """L2, T3: verify starts the round and says the rest, so the brief only names it in its closing sentence."""
        self.assertNotIn("- Review,", self.read("worker.md"))
        self.assertIn("when Review is on, first commit and run `{ht} verify {at}`", _read("mods", "tasks", "bin", "ouroboros_task", "launch.py"))

    def test_the_worker_names_tasks_by_title(self):
        w = self.read("worker.md")
        self.assertIn("Name tasks by title wherever the person reads", w)
        self.assertIn("is for commands only", w)
        self.assertIn("[@Fix login](task:", _read("archetypes", "rules", "chat-tags.md"))   # when a task mention arrives

    def test_the_proof_rule_starts_with_for_you(self):
        proof = _read("archetypes", "rules", "proof.md")   # T3: with `ouroboros-artifact` itself
        self.assertLess(proof.index('"For you"'), proof.index("what changed"))
        for words in ("check or decide", "couldn't prove", "decided alone"):
            self.assertIn(words, proof)


class ShellScripts(unittest.TestCase):
    """#731: macOS /bin/sh is bash 3.2, which scans a here-doc inside $( ) for quotes, so one apostrophe in its
    text breaks the whole script ("unexpected EOF while looking for matching `''"). Shipped scripts keep
    here-docs out of $( ), and each one parses."""

    def test_found_the_scripts(self):
        names = {os.path.relpath(f, ROOT) for f in shell_scripts()}
        self.assertIn(os.path.join("hooks", "session-note.sh"), names)
        self.assertIn("install.sh", names)
        self.assertIn(os.path.join("hooks", "ask-hook.sh"), names)
        self.assertIn(os.path.join("bin", "ouroboros-browser"), names)
        self.assertIn(os.path.join("bin", "ouroboros-desktop"), names)

    def test_no_here_doc_inside_command_substitution(self):
        # $( up to its first ), across lines, holding a here-doc (<< or <<-, not the <<< here-string)
        pat = re.compile(r"\$\([^)]*?(?<!<)<<-?(?!<)\s*['\"]?\w")
        for f in shell_scripts():
            with open(f, encoding="utf-8") as fh:
                m = pat.search(fh.read())
            self.assertIsNone(m, f"{os.path.relpath(f, ROOT)}: here-doc inside $( ): {m and m.group(0)!r}")

    def test_pattern_catches_the_old_note(self):
        pat = re.compile(r"\$\([^)]*?(?<!<)<<-?(?!<)\s*['\"]?\w")
        self.assertTrue(pat.search("note=$(cat <<'JSON'\nthe person's message\nJSON\n)"))
        self.assertTrue(pat.search("x=$(\n  cat <<EOF\nhi\nEOF\n)"))
        self.assertFalse(pat.search('new=$(jq -r .a <<<"$out")'))

    def test_no_bash4_builtins(self):
        # #736: macOS's /bin/bash 3.2 has no mapfile/readarray; restart.sh died there before restarting anything
        pat = re.compile(r"^[^#\n]*\b(mapfile|readarray)\b", re.M)
        for f in shell_scripts():
            with open(f, encoding="utf-8") as fh:
                m = pat.search(fh.read())
            self.assertIsNone(m, f"{os.path.relpath(f, ROOT)}: bash 4's {m and m.group(1)} (a while read loop works on 3.2)")

    def test_each_parses(self):
        # #908: macOS's bash is 3.2, and `bash -n` on a script that quotes an apostrophe inside a double-quoted ${...}
        # fails there ("syntax error near unexpected token `('"); plain bash fails it too, bash --posix and dash don't.
        # So every script parses under plain bash, and one whose first line says sh also under sh (dash here).
        import shutil
        import subprocess
        for f in shell_scripts():
            with open(f, encoding="utf-8") as fh:
                first = fh.readline()
            runs = [["bash", "-n"]] + ([] if "bash" in first else [["sh", "-n"]])
            for cmd in runs:
                if not shutil.which(cmd[0]):
                    continue
                out = subprocess.run(cmd + [f], capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, f"{' '.join(cmd)} {os.path.relpath(f, ROOT)}: {out.stderr}")


class SessionNote(unittest.TestCase):
    """SHEP-42, SHEP-48: the chat's SessionStart hook (hooks/session-note.sh) adds every agent's Reactions
    words (ouroboros-task _session-note, on or off by its space) to its JSON: a Guide's, a task worker's, an
    agent tab's. Outside Herdr it says nothing. hc and ouroboros-task are fakes."""

    def run_hook(self, role, terminal="t5", stdin=""):
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("jq"):
            self.skipTest("needs jq")
        d = tempfile.mkdtemp()
        log = os.path.join(d, "asked")
        with open(os.path.join(d, "hc"), "w") as f:
            f.write(f"#!/bin/sh\necho '{json.dumps({'labels': {'ouroboros.role': role} if role else {}})}'\n")
        # what _session-note prints: JSON string content, escaped
        with open(os.path.join(d, "words"), "w") as f:
            f.write(json.dumps(' Reactions (on in Settings): <hc react="👀" to="x"/>', ensure_ascii=False)[1:-1])
        with open(os.path.join(d, "ouroboros-task"), "w") as f:
            f.write(f"#!/bin/sh\necho \"$@\" >> {log}\ncat {d}/words\n")
        for x in ("hc", "ouroboros-task"):
            os.chmod(os.path.join(d, x), 0o755)
        env = {**os.environ, "PATH": f"{d}:{os.environ['PATH']}", "HC_TERMINAL_ID": terminal}
        if not terminal:
            env.pop("HC_TERMINAL_ID")
        out = subprocess.run(["sh", os.path.join(ROOT, "hooks", "session-note.sh")], capture_output=True, text=True, env=env, input=stdin)
        if not terminal:
            return out.stdout, os.path.exists(log)
        ctx = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
        if not os.path.exists(log):
            return ctx, ""
        with open(log) as f:
            return ctx, f.read()

    def test_an_assistant_gets_its_reactions_words(self):
        ctx, asked = self.run_hook("coordinator")
        self.assertEqual(ctx, ' Reactions (on in Settings): <hc react="👀" to="x"/>')   # only _session-note's words
        self.assertEqual(asked.split(), ["_session-note", "t5"])

    def test_a_worker_and_an_agent_tab_get_theirs_too(self):
        for role, terminal in ((None, "t9"), ("", "t11")):
            ctx, asked = self.run_hook(role, terminal)
            self.assertEqual(ctx, ' Reactions (on in Settings): <hc react="👀" to="x"/>')
            self.assertEqual(asked.split(), ["_session-note", terminal])

    def test_it_passes_on_how_the_session_started(self):
        """Claude Code and Codex give the hook their JSON on stdin; its source (clear, compact...) goes to ouroboros-task, so
        a Guide is pointed back at its instructions after /clear or /compact. None: asked as before."""
        for src in ("clear", "compact", "startup"):
            _, asked = self.run_hook("coordinator", stdin=json.dumps({"session_id": "x", "hook_event_name": "SessionStart", "source": src, "cwd": "/a b"}, indent=1))
            self.assertEqual(asked.split(), ["_session-note", "t5", "--source", src])
        _, asked = self.run_hook("coordinator", stdin="")
        self.assertEqual(asked.split(), ["_session-note", "t5"])

    def test_outside_herdr_it_says_nothing(self):
        out, asked = self.run_hook(None, "")
        self.assertEqual(out, "")
        self.assertFalse(asked)


class TestsOnAThrowawayHome(unittest.TestCase):
    """SHEP-147: no test reaches the person's real home (its question hook, chat cards, data, herdr-core)."""

    def test_every_test_file_loads_the_guard_first(self):
        import ast
        for f in sorted(os.listdir(J("test"))):
            if f.startswith("test") and f.endswith(".py"):
                body = ast.parse(open(J("test", f)).read()).body
                first = next(n for n in body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)))
                self.assertTrue(isinstance(first, ast.Import) and first.names[0].name == "home_guard",
                                f"test/{f}: `import home_guard` must be its first statement")
        preload = open(J("test", "preload.ts")).read()
        self.assertIn("OUROBOROS_HC", preload)
        self.assertIn("HC_TERMINAL_SOCKET", preload)

    def test_the_run_is_on_a_throwaway_home(self):
        self.assertNotEqual(os.path.realpath(os.path.expanduser("~")), home_guard.REAL)
        for k in ("HC_TERMINAL_SOCKET", "HC_TERMINAL_ID", "HERDR_APP_HOME"):
            self.assertNotIn(k, os.environ)

    def test_touching_the_real_home_fails_at_once(self):
        import subprocess
        hook = os.path.join(home_guard.REAL, ".local", "share", "ouroboros-tools", "ask", "ask-hook.sh")
        with self.assertRaises(home_guard.RealHome):
            open(hook)
        with self.assertRaises(home_guard.RealHome):
            open(os.path.join(home_guard.REAL, ".config", "herdr-app", "data", "chat-asks", "req", "x.json"), "w")
        with self.assertRaises(home_guard.RealHome):
            subprocess.run(["true"], env={"HOME": home_guard.REAL, "PATH": os.environ["PATH"]})
        with self.assertRaises(home_guard.RealHome):
            subprocess.run(["true"], env={"PATH": os.environ["PATH"]})
        # this repo's own files are fine, wherever its worktree lives
        open(J("README.md")).close()
        subprocess.run(["true"], check=True)


class TerminalAndScreenInMenus(unittest.TestCase):
    """Terminal and Screen are rows of the space's name menu and the task's ⋯ menu, never header buttons."""

    def src(self, name):
        with open(os.path.join(ROOT, 'web', 'plugins', name, 'client.tsx')) as f:
            return f.read()

    def test_no_header_buttons(self):
        for name in ('terminal', 'screens'):
            s = self.src(name)
            self.assertNotIn('reg.header.push', s, name)
            self.assertNotIn('reg.taskHeader.push', s, name)

    def test_rows_in_both_menus(self):
        t, sc = self.src('terminal'), self.src('screens')
        self.assertIn('spaceTermRow', t)
        self.assertIn('taskTermRow', t)
        self.assertEqual(sc.count('screenRow(getState().ui'), 2)

    def test_header_keeps_tasks_and_artifacts(self):
        for name in ('tasks', 'artifacts'):
            self.assertIn('reg.header.push', self.src(name), name)

    def test_no_voice_button_in_the_header(self):
        # the voice call's button is the message box's round button (SHEP-363)
        self.assertNotIn('reg.header.push', self.src('voice'))


class NoLeaks(unittest.TestCase):
    """Nothing tracked names a real person's setup: a home folder other than a made-up one, or a word from the
    person's own denylist (OUROBOROS_LEAK_DENYLIST, or `leak-denylist` in the git common dir: never committed), each
    word matched as a prefix (`mybox` catches `mybox2`)."""
    MADE_UP = {"me", "x", "y", "u", "someone", "demo", "sam", "jane"}   # the homes our examples use
    HOME = re.compile(r"/(?:Users|home)/([A-Za-z0-9._-]+)")

    @staticmethod
    def denylist(root):
        words = re.split(r"[,\s]+", os.environ.get("OUROBOROS_LEAK_DENYLIST", ""))
        common = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True).stdout.strip()
        f = os.path.join(common, "leak-denylist")
        if common and os.path.isfile(f):
            with open(f, encoding="utf-8") as fh:
                words += re.split(r"[,\s]+", "\n".join(w.split("#")[0] for w in fh))
        return [w for w in words if w]

    @classmethod
    def leaks(cls, root, deny):
        deny_re = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(map(re.escape, deny)) + r")", re.I) if deny else None
        files = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, check=True).stdout.split(b"\0")
        for rel in filter(None, files):
            p = os.path.join(root, rel.decode())
            if not os.path.isfile(p):
                continue
            with open(p, "rb") as fh:
                data = fh.read()
            if b"\0" in data[:8192]:
                continue
            for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                bad = [m.group(0) for m in cls.HOME.finditer(line) if m.group(1) not in cls.MADE_UP]
                bad += deny_re.findall(line) if deny_re else []
                if bad:
                    yield f"{rel.decode()}:{n}: {', '.join(bad)}"

    def test_a_planted_marker_is_caught(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            with open(os.path.join(d, "a.md"), "w") as f:
                f.write("ok: /home/me/dev/shop and /Users/sam\nbad: /Users/" + "pat/x\nbad: on hostbox-7 too\n")
            subprocess.run(["git", "-C", d, "add", "a.md"], check=True)
            self.assertEqual(list(self.leaks(d, ["hostbox"])), ["a.md:2: /Users/" + "pat", "a.md:3: hostbox"])
            self.assertEqual(list(self.leaks(d, [])), ["a.md:2: /Users/" + "pat"])

    def test_nothing_tracked_leaks(self):
        if subprocess.run(["git", "-C", ROOT, "rev-parse"], capture_output=True).returncode:
            self.skipTest("not a git checkout (a git archive copy)")
        found = list(self.leaks(ROOT, self.denylist(ROOT)))
        self.assertEqual(found, [], "personal setup in tracked files: use repo-relative paths and made-up examples")


def _read(*p):
    with open(J(*p), encoding="utf-8") as f:
        return f.read()


def _doc_table(heading):
    """docs/ouroboros.md's table under `heading`: its rows as lists of cells, the header and rule left out."""
    text = _read("docs", "ouroboros.md")
    part = text[text.index(heading + "\n"):]
    rows = []
    for line in part.splitlines()[1:]:
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip("|").split("|")])
        elif rows:
            break
    return rows[2:]


def _sources_digest():
    """What renders the brief fixture's closing line and Settings block, with every top-level name of those modules it
    reaches (OWN, PROOF_WORDS, own_path...): when any changes, the fixture is re-rendered."""
    import ast
    import hashlib
    defs = {}
    for rel in SeedBudgets.RENDER_MODULES:
        src = _read("mods", "tasks", "bin", "ouroboros_task", rel)
        for n in ast.parse(src).body:
            names = ([n.name] if isinstance(n, (ast.FunctionDef, ast.ClassDef)) else
                     [t.id for t in getattr(n, "targets", [getattr(n, "target", None)]) if isinstance(t, ast.Name)])
            for name in names:
                defs.setdefault(name, (n, ast.get_source_segment(src, n)))
    todo, seen = list(SeedBudgets.RENDERERS), set()
    while todo:
        name = todo.pop()
        if name in seen or name not in defs:
            continue
        seen.add(name)
        todo += [x.id for x in ast.walk(defs[name][0]) if isinstance(x, ast.Name)]
    h = hashlib.sha256()
    for name in sorted(seen):
        h.update(defs[name][1].encode())
    return h.hexdigest()[:16]


class SeedBudgets(unittest.TestCase):
    """docs/ouroboros.md "Budgets": every seed's size (characters; a token is 4) against its ceiling in
    test/seed-ceilings.json. A seed over its doc budget needs a ceiling, starts at its size and only goes down: it
    fails above it, and more than SLACK under it (lower the ceiling). The worker's brief is templates/worker.md plus
    test/fixtures/brief-tail.txt, the closing line and Settings block a live brief rendered."""
    CEILINGS, BRIEF = J("test", "seed-ceilings.json"), J("test", "fixtures", "brief-tail.txt")
    SLACK = 0.05
    RENDERERS = ("closing_line", "browser_line", "settings_block")
    RENDER_MODULES = ("launch.py", "browsers.py", "settings.py", "agents.py")
    WORKER = {"kind": "worker", "task": "SHOP-2", "title": "Fix login on the phone", "space_name": "shop", "guide": "t3",
              "archetype": "worker", "version": "89dc8178"}

    @staticmethod
    def budgets():
        """{seed: budget in characters}: the doc's row without its parenthesis, its Budget's first number x 4."""
        return {re.sub(r"\s*\(.*\)$", "", r[0]): int(re.search(r"\d[\d,]*", r[2]).group().replace(",", "")) * 4
                for r in _doc_table("### Budgets")}

    @staticmethod
    def problems(sizes, budgets, ceilings, base=None):
        """sizes {seed: chars or {name: chars}}; ceilings likewise; base: the ceilings on the base branch, or None."""
        out = []
        for seed, ceil in ceilings.items():
            if isinstance(ceil, dict) != isinstance(sizes.get(seed), dict):
                out.append(f"{seed}: its ceiling and its size are not the same shape (one number, or one per file)")
            elif isinstance(ceil, dict):
                out += [f"{seed}: {n}: a ceiling for a file that is gone" for n in ceil if n not in sizes[seed]]
        if out:
            return out
        for seed, size in sizes.items():
            if seed not in budgets:
                out.append(f"{seed}: no budget in the doc")
                continue
            for name, n in (size.items() if isinstance(size, dict) else [(None, size)]):
                label = f"{seed}: {name}" if name else seed
                ceil = ceilings.get(seed, {}).get(name) if name else ceilings.get(seed)
                was = (base.get(seed, {}).get(name) if name else base.get(seed)) if base is not None else None
                if ceil is None:
                    if n > budgets[seed]:
                        out.append(f"{label}: {n} characters, over its budget {budgets[seed]} with no ceiling")
                elif ceil <= budgets[seed]:
                    out.append(f"{label}: ceiling {ceil} is within its budget {budgets[seed]}: remove it")
                elif n > ceil:
                    out.append(f"{label}: {n} characters, over its ceiling {ceil}")
                elif n < ceil * (1 - SeedBudgets.SLACK):
                    out.append(f"{label}: {n} characters, well under its ceiling {ceil}: lower it to {n}")
                if ceil is not None and base is not None and (was is None or ceil > was):
                    out.append(f"{label}: ceiling raised from {was or 'its budget'} to {ceil}: ceilings only go down")
        return out

    def sizes(self):
        sys.path.insert(0, J("mods", "tasks", "bin"))
        from ouroboros_task import launch, ouro, reactions, scope
        tail = _read(self.BRIEF)
        sb = tail[tail.index("Settings: "):]
        files = lambda d: {f[:-3]: len(_read(d, f)) for f in sorted(os.listdir(J(d))) if f.endswith(".md")}
        return {
            "A worker's SessionStart, all hooks": len("\n".join([ouro.bearings(self.WORKER), ouro.PINNED,
                                                                  reactions.note(True, True, True, hooked=True)])),
            # its scope's line at its longest (scope.py cuts it there)
            "A Guide's SessionStart, without its Settings block": len(ouro.bearings({"kind": "guide", "space_name": "shop"}) + "\n"
                                                                      + reactions.GUIDE) + 2 + max(scope.GUIDE_CAP, scope.OKEANOS_CAP),
            "A worker's brief without its task": len(_read("templates", "worker.md")) + len(tail),
            "A Guide's start": len(_read("templates", "assistant.md")),
            "`reviewer.md`": len(_read("templates", "reviewer.md")),
            "The Settings block": len(sb),
            "An archetype's file, frontmatter included": files("archetypes"),
            "A context rule's file": files(os.path.join("archetypes", "rules")),
            "One hook answer": ouro.CAP,
            "A lean start's own flags": len(" ".join(launch.LEAN_CLAUDE)),
        }

    def base_ceilings(self):
        """The ceilings file where this branch left main, or None (no main here, as on GitHub's shallow checkout, or
        no file there yet)."""
        for ref in ("origin/main", "main"):
            mb = subprocess.run(["git", "-C", ROOT, "merge-base", "HEAD", ref], capture_output=True, text=True)
            if mb.returncode == 0:
                got = subprocess.run(["git", "-C", ROOT, "show", f"{mb.stdout.strip()}:test/seed-ceilings.json"],
                                     capture_output=True, text=True)
                return json.loads(got.stdout)["ceilings"] if got.returncode == 0 else None
        return None

    def test_a_seed_over_its_ceiling_fails(self):
        budgets = {"seed": 400, "family": 800}
        ceilings = {"seed": 1000, "family": {"lead": 2000}}
        self.assertEqual(self.problems({"seed": 1000, "family": {"lead": 2000, "helper": 700}}, budgets, ceilings), [])
        self.assertEqual(self.problems({"seed": 1001, "family": {"lead": 2000}}, budgets, ceilings),
                         ["seed: 1001 characters, over its ceiling 1000"])
        self.assertEqual(self.problems({"seed": 960, "family": {"lead": 2000, "new": 801}}, budgets, ceilings),
                         ["family: new: 801 characters, over its budget 800 with no ceiling"])
        self.assertEqual(self.problems({"seed": 500, "family": {"lead": 2000}}, budgets, ceilings),
                         ["seed: 500 characters, well under its ceiling 1000: lower it to 500"])
        self.assertEqual(self.problems({"seed": 1000, "family": {"lead": 2000}}, budgets, ceilings, base={"seed": 990, "family": {"lead": 2000}}),
                         ["seed: ceiling raised from 990 to 1000: ceilings only go down"])
        self.assertEqual(self.problems({"seed": 300, "family": {}}, budgets, {"seed": 400}),
                         ["seed: ceiling 400 is within its budget 400: remove it"])
        self.assertEqual(self.problems({"seed": 1000, "family": {"lead": 2000, "helper": 5000}}, budgets,
                                       {"seed": 1000, "family": {"lead": 2000, "helper": 5000}}, base=ceilings),
                         ["family: helper: ceiling raised from its budget to 5000: ceilings only go down"])
        self.assertEqual(self.problems({"seed": 1000, "family": {}}, budgets, ceilings),
                         ["family: lead: a ceiling for a file that is gone"])

    def test_every_seed_within_its_ceiling(self):
        with open(self.CEILINGS) as f:
            ceilings = json.load(f)["ceilings"]
        budgets = self.budgets()
        self.assertEqual(set(ceilings) - set(budgets), set(), "a ceiling for a seed the doc's Budgets doesn't have")
        self.assertEqual(self.problems(self.sizes(), budgets, ceilings, self.base_ceilings()), [])

    def test_the_worker_brief_is_within_its_budget(self):
        """T4: a worker's brief without its task fits its budget, with no ceiling left to lean on."""
        seed = "A worker's brief without its task"
        with open(self.CEILINGS) as f:
            self.assertNotIn(seed, json.load(f)["ceilings"])
        self.assertLessEqual(self.sizes()[seed], self.budgets()[seed])

    def test_the_rest_is_within_its_budget(self):
        """T7: reviewer.md, the Settings block and every archetype file fit their budgets, with no ceilings left."""
        seeds = ("`reviewer.md`", "The Settings block", "An archetype's file, frontmatter included")
        with open(self.CEILINGS) as f:
            ceilings = json.load(f)["ceilings"]
        self.assertEqual([x for x in seeds if x in ceilings], [])
        sizes, budgets = self.sizes(), self.budgets()
        for seed in seeds:
            for name, n in (sizes[seed].items() if isinstance(sizes[seed], dict) else [(seed, sizes[seed])]):
                self.assertLessEqual(n, budgets[seed], name)

    def test_the_brief_fixture_is_rendered_from_todays_code(self):
        with open(self.CEILINGS) as f:
            pinned = json.load(f)["brief renderers"]
        self.assertEqual(_sources_digest(), pinned, "closing_line, browser_line or the Settings block changed: re-render "
                         "test/fixtures/brief-tail.txt from a live task's brief (made-up paths and key), then set "
                         '"brief renderers" in test/seed-ceilings.json to the digest above')


class GuidanceInventory(unittest.TestCase):
    """docs/ouroboros.md "Where each piece of guidance arrives": test/guidance-inventory.json names, for each row, the
    shipped rule id it moved to, or the file it stays in with a phrase from it; guidance not built yet says so. A row
    dropped from its file or rule fails here, as surely as an oversized seed."""
    INVENTORY = J("test", "guidance-inventory.json")

    @staticmethod
    def rule_ids():
        d = J("archetypes", "rules")
        ids = set()
        for f in os.listdir(d):
            m = re.search(r"^id:\s*(\S+)", _read(d, f), re.M)
            if m:
                ids.add(m.group(1))
        return ids

    @staticmethod
    def problems(rows, rule_ids, read):
        out = []
        for r in rows:
            g = r["guidance"]
            if r.get("not built"):
                continue
            if "rule" in r:
                if r["rule"] not in rule_ids:
                    out.append(f"{g}: no shipped rule has id {r['rule']}")
            elif r["phrase"] not in read(r["file"]):
                out.append(f"{g}: {r['file']} no longer says {r['phrase']!r}")
        return out

    def test_a_row_found_nowhere_fails(self):
        files = {"templates/worker.md": "Say how it's going: every 5 minutes"}
        rows = [{"guidance": "Status", "file": "templates/worker.md", "phrase": "Say how it's going"},
                {"guidance": "Lockfiles", "rule": "lockfiles"},
                {"guidance": "Gone", "file": "templates/worker.md", "phrase": "Secrets"},
                {"guidance": "Moved", "rule": "secrets"},
                {"guidance": "Later", "not built": True}]
        self.assertEqual(self.problems(rows, {"lockfiles"}, files.get),
                         ["Gone: templates/worker.md no longer says 'Secrets'", "Moved: no shipped rule has id secrets"])

    def test_every_row_is_where_the_inventory_says(self):
        with open(self.INVENTORY, encoding="utf-8") as f:
            rows = json.load(f)
        doc = {r[0]: r[1] for r in _doc_table("### Where each piece of guidance arrives")}
        self.assertEqual([r["guidance"] for r in rows], list(doc), "the inventory lists the doc's rows, in order")
        for r in rows:
            self.assertEqual(bool(r.get("not built")), doc[r["guidance"]] == "—", r["guidance"])
        self.assertEqual(self.problems(rows, self.rule_ids(), _read), [])
