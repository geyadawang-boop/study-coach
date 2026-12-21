#!/usr/bin/env node
"use strict";

// 零依赖安装器：把 skill 文件复制进 Agent 技能目录，或检查安装完整性。
// 只覆盖同名文件，不删除目标目录中的任何内容。

const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");

const pkg = require("../../package.json");
const ROOT = path.resolve(__dirname, "..", "..");
const DIRS = ["agents", "references", "scripts", "subjects", "知识库模板"];
const FILES = ["SKILL.md", "README.md"];
const SKIP = new Set(["__pycache__", ".index", "学习库", ".git", "node_modules"]);
const MIN_PYTHON = [3, 11];

function usage() {
  console.log(`study-coach ${pkg.version}

用法：
  study-coach install [--dest <目录>] [--force]   复制 skill 到技能目录
  study-coach doctor [--dest <目录>] [--kb <库>]  检查安装和可选的学习库
  study-coach --version                           打印版本

install 默认目标：${path.join(os.homedir(), ".trae-cn", "skills", "study-coach")}
目标已有 SKILL.md 时需加 --force；install 不会删除任何文件。`);
}

function fail(message) {
  console.error(`study-coach: ${message}`);
  process.exit(1);
}

function parse(argv) {
  const [command = "help", ...rest] = argv;
  const opts = { command, dest: null, kb: null, force: false };
  for (let i = 0; i < rest.length; i += 1) {
    const arg = rest[i];
    if (arg === "--dest" || arg === "-d") opts.dest = rest[++i];
    else if (arg.startsWith("--dest=")) opts.dest = arg.slice("--dest=".length);
    else if (arg === "--kb") opts.kb = rest[++i];
    else if (arg.startsWith("--kb=")) opts.kb = arg.slice("--kb=".length);
    else if (arg === "--force" || arg === "-f") opts.force = true;
    else if (arg === "--help" || arg === "-h") opts.command = "help";
    else fail(`未知参数：${arg}（用 --help 查看用法）`);
  }
  return opts;
}

function copyTree(src, dest) {
  fs.cpSync(src, dest, {
    recursive: true,
    filter: (from) => {
      const name = path.basename(from);
      return !SKIP.has(name) && !name.endsWith(".pyc") && !name.endsWith(".pyo");
    },
  });
}

function install(opts) {
  const dest = path.resolve(
    opts.dest || path.join(os.homedir(), ".trae-cn", "skills", "study-coach")
  );
  if (dest === ROOT || dest.startsWith(ROOT + path.sep)) {
    fail(`目标目录不能是包本身或其子目录：${dest}`);
  }
  if (!opts.force && fs.existsSync(path.join(dest, "SKILL.md"))) {
    fail(`目标已有 SKILL.md：${dest}\n确认覆盖请加 --force（仍不会删除其他文件）`);
  }
  if (path.basename(dest) !== "study-coach") {
    console.warn("提示：目录名不是 study-coach，SKILL.md 的 name 校验与 Agent 加载都会对不上。");
  }
  fs.mkdirSync(dest, { recursive: true });
  for (const file of FILES) {
    fs.copyFileSync(path.join(ROOT, file), path.join(dest, file));
  }
  for (const dir of DIRS) {
    copyTree(path.join(ROOT, dir), path.join(dest, dir));
  }
  console.log(`已安装到 ${dest}`);
  console.log(`下一步：把该目录配置为 Agent 技能，或运行 study-coach doctor --dest "<安装目录>"`);
}

function pythonVersion(python) {
  const probe = spawnSync(
    python,
    ["-c", "import sys;print('%d.%d' % sys.version_info[:2])"],
    { encoding: "utf-8" }
  );
  if (probe.error || probe.status !== 0) return null;
  const [major, minor] = String(probe.stdout || "").trim().split(".").map(Number);
  return Number.isFinite(major) && Number.isFinite(minor) ? [major, minor] : null;
}

function doctor(opts) {
  const root = opts.dest ? path.resolve(opts.dest) : ROOT;
  const manifest = path.join(root, "references", "capabilities.json");
  for (const name of [...DIRS, ...FILES, "references/capabilities.json"]) {
    if (!fs.existsSync(path.join(root, name))) fail(`安装不完整，缺少 ${name}`);
  }
  let capabilities;
  try {
    capabilities = JSON.parse(fs.readFileSync(manifest, "utf8")).capabilities;
  } catch (err) {
    fail(`无法读取能力清单：${err.message}`);
  }
  if (!Array.isArray(capabilities) || !capabilities.length) fail("能力清单为空");
  for (const { entry, reference } of capabilities) {
    for (const name of (reference ? [entry, reference] : [entry])) {
      if (!name || !fs.existsSync(path.join(root, name))) fail(`缺少能力文件：${name}`);
    }
  }
  const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
  const version = pythonVersion(python);
  if (!version) {
    console.error(`study-coach: 找不到可用的 Python（${python}）。本 Skill 的核心脚本需要 Python 3.11+。`);
    console.error("装好 Python 后重试，或用 PYTHON 环境变量指定解释器路径。");
    process.exit(2);
  }
  if (version[0] < MIN_PYTHON[0] || (version[0] === MIN_PYTHON[0] && version[1] < MIN_PYTHON[1])) {
    console.error(
      `study-coach: 当前 Python ${version.join(".")} 低于要求的 ${MIN_PYTHON.join(".")}` +
        `（推荐 3.12 / 3.13），升级解释器或换 PYTHON 后重试。`
    );
    process.exit(2);
  }
  console.log(`安装文件齐全，${capabilities.length} 项能力，Python ${version.join(".")}`);
  if (!opts.kb) return;
  const args = [path.join(root, "scripts", "kb_health.py"), path.resolve(opts.kb)];
  const result = spawnSync(python, args, { stdio: "inherit" });
  if (result.error) {
    console.error(`study-coach: 调用 Python 失败（${python}）：${result.error.message}`);
    process.exit(2);
  }
  process.exit(result.status === null ? 2 : result.status);
}

const opts = parse(process.argv.slice(2));
switch (opts.command) {
  case "install":
    install(opts);
    break;
  case "doctor":
    doctor(opts);
    break;
  case "version":
  case "--version":
  case "-v":
    console.log(pkg.version);
    break;
  default:
    usage();
}
