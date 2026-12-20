#!/usr/bin/env node
/**
 * Copy npm frontend packages into app/static so Django can serve them.
 */
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const modules = path.join(root, "node_modules");
const staticDir = path.join(root, "app", "static");

function ensureDir(dir) {
  fs.mkdirSync(dir, { recursive: true });
}

function copyFile(from, to) {
  if (!fs.existsSync(from)) {
    throw new Error(`Missing vendor file: ${from}`);
  }
  ensureDir(path.dirname(to));
  fs.copyFileSync(from, to);
}

function copyDir(from, to) {
  if (!fs.existsSync(from)) {
    throw new Error(`Missing vendor directory: ${from}`);
  }
  ensureDir(to);
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    const src = path.join(from, entry.name);
    const dest = path.join(to, entry.name);
    if (entry.isDirectory()) {
      copyDir(src, dest);
    } else if (entry.isFile()) {
      copyFile(src, dest);
    }
  }
}

function copyIfExists(from, to) {
  if (fs.existsSync(from)) {
    copyFile(from, to);
  }
}

function writeVollkornCss() {
  const srcPath = path.join(modules, "@fontsource", "vollkorn", "900-italic.css");
  if (!fs.existsSync(srcPath)) {
    throw new Error(`Missing vendor file: ${srcPath}`);
  }
  const rewritten = fs
    .readFileSync(srcPath, "utf8")
    .replace(
      /url\(\.\/files\/([^)]+\.woff2)\) format\('woff2'\), url\(\.\/files\/[^)]+\.woff\) format\('woff'\)/g,
      "url('../fonts/vollkorn/$1') format('woff2')"
    );
  const css =
    "/* Vollkorn italic 900, self-hosted from @fontsource/vollkorn (SIL Open Font License 1.1) */\n" +
    rewritten;
  fs.writeFileSync(path.join(staticDir, "css", "vollkorn.css"), css);
}

copyFile(
  path.join(modules, "bootstrap", "dist", "css", "bootstrap.min.css"),
  path.join(staticDir, "css", "bootstrap.min.css")
);
copyFile(
  path.join(modules, "bootstrap", "dist", "css", "bootstrap.min.css.map"),
  path.join(staticDir, "css", "bootstrap.min.css.map")
);
copyFile(
  path.join(modules, "bootstrap", "dist", "js", "bootstrap.bundle.min.js"),
  path.join(staticDir, "js", "bootstrap.bundle.min.js")
);
copyFile(
  path.join(modules, "bootstrap", "dist", "js", "bootstrap.bundle.min.js.map"),
  path.join(staticDir, "js", "bootstrap.bundle.min.js.map")
);
copyFile(
  path.join(modules, "bootstrap", "dist", "js", "bootstrap.min.js"),
  path.join(staticDir, "js", "bootstrap.min.js")
);
copyIfExists(
  path.join(modules, "bootstrap", "dist", "js", "bootstrap.min.js.map"),
  path.join(staticDir, "js", "bootstrap.min.js.map")
);

const iconsRoot = path.join(modules, "bootstrap-icons");
const iconsDest = path.join(staticDir, "css", "bootstrap-icons");
copyFile(
  path.join(iconsRoot, "bootstrap-icons.svg"),
  path.join(iconsDest, "bootstrap-icons.svg")
);
copyDir(path.join(iconsRoot, "font"), path.join(iconsDest, "font"));
for (const name of fs.readdirSync(path.join(iconsRoot, "icons"))) {
  if (name.endsWith(".svg")) {
    copyFile(
      path.join(iconsRoot, "icons", name),
      path.join(iconsDest, name)
    );
  }
}

copyFile(
  path.join(modules, "quill", "dist", "quill.min.js"),
  path.join(staticDir, "js", "quill.min.js")
);
copyIfExists(
  path.join(modules, "quill", "dist", "quill.min.js.map"),
  path.join(staticDir, "js", "quill.min.js.map")
);
copyFile(
  path.join(modules, "quill", "dist", "quill.snow.css"),
  path.join(staticDir, "css", "quill.snow.css")
);

copyFile(
  path.join(modules, "jquery", "dist", "jquery.min.js"),
  path.join(staticDir, "js", "jquery.min.js")
);
copyFile(
  path.join(modules, "sortablejs", "Sortable.min.js"),
  path.join(staticDir, "js", "Sortable.min.js")
);
copyFile(
  path.join(modules, "bootstrap-table", "dist", "bootstrap-table.min.js"),
  path.join(staticDir, "js", "bootstrap-table.min.js")
);
copyFile(
  path.join(modules, "bootstrap-table", "dist", "bootstrap-table.min.css"),
  path.join(staticDir, "css", "bootstrap-table.min.css")
);

copyFile(
  path.join(modules, "d3", "d3.min.js"),
  path.join(staticDir, "js", "d3.v3.min.js")
);
copyFile(
  path.join(modules, "chart.js", "dist", "chart.umd.min.js"),
  path.join(staticDir, "js", "chart.umd.min.js")
);
copyIfExists(
  path.join(modules, "chart.js", "dist", "chart.umd.min.js.map"),
  path.join(staticDir, "js", "chart.umd.min.js.map")
);

const vollkornFiles = path.join(modules, "@fontsource", "vollkorn", "files");
const vollkornDest = path.join(staticDir, "fonts", "vollkorn");
ensureDir(vollkornDest);
for (const name of fs.readdirSync(vollkornDest)) {
  if (name.endsWith(".woff2") || name.endsWith(".woff")) {
    fs.unlinkSync(path.join(vollkornDest, name));
  }
}
for (const name of fs.readdirSync(vollkornFiles)) {
  if (name.includes("900") && name.includes("italic") && name.endsWith(".woff2")) {
    copyFile(path.join(vollkornFiles, name), path.join(vollkornDest, name));
  }
}
copyFile(
  path.join(modules, "@fontsource", "vollkorn", "LICENSE"),
  path.join(vollkornDest, "OFL.txt")
);
writeVollkornCss();

console.log("Copied frontend vendor files into app/static");
