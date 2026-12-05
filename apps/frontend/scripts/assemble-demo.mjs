// Join the title card and the Playwright recording into var/demo/demo.mp4, speeding up long waits.
// Run with `npm run demo:assemble` after `npm run demo`.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { copyFile, mkdir, readFile, rename, rm } from "node:fs/promises";
import { fileURLToPath, pathToFileURL } from "node:url";

export const WAIT_SPEEDUP = 4;
/** A wait this long or shorter stays in real time. */
export const LONG_WAIT_S = 10;
export const TITLE_SECONDS = 4;
const FPS = 25;

const ROOT = new URL("../../../", import.meta.url);
const OUT_DIR = new URL("var/demo/", ROOT);

/** Throw unless the take reached scene 8 (the demo spec writes complete: true only then). */
/** ffmpeg writes to the temp path; only a finished file is renamed to the final one. */
export function outputPaths(finalPath) {
  return { tmp: finalPath.replace(/(\.[^./\\]+)$/, ".tmp$1"), final: finalPath };
}

export function assertComplete(marksFile) {
  if (!marksFile || marksFile.complete !== true) {
    throw new Error("refusing to assemble: the take did not reach scene 8 (complete is not true)");
  }
}

/**
 * Turn scene marks into ordered trim segments. Waits longer than LONG_WAIT_S play at `speed`;
 * everything else, including gaps between marks, plays in real time.
 */
export function buildSegments(marks, speed = WAIT_SPEEDUP) {
  const sorted = [...marks].sort((a, b) => a.start_s - b.start_s);
  const segments = [];
  const push = (scene, start, end, factor) => {
    if (end <= start) return;
    segments.push({
      scene,
      start,
      end,
      speed: factor,
      filter: `trim=start=${start}:end=${end},setpts=${1 / factor}*(PTS-STARTPTS)`,
    });
  };
  let cursor = 0;
  for (const m of sorted) {
    // Clip anything already emitted, so overlapping marks never play the same footage twice.
    const start = Math.max(m.start_s, cursor);
    push(0, cursor, start, 1);
    const fast = m.kind === "wait" && m.end_s - start > LONG_WAIT_S;
    push(m.scene, start, m.end_s, fast ? speed : 1);
    cursor = Math.max(cursor, m.end_s);
  }
  return segments;
}

/** Length of the final video: the title card plus every segment at its speed. */
export function estimateSeconds(segments, titleSeconds = TITLE_SECONDS) {
  return segments.reduce((sum, s) => sum + (s.end - s.start) / s.speed, titleSeconds);
}

/** ffmpeg filter_complex: title still first, then the recording segments, all concatenated. */
export function buildFilterComplex(segments) {
  const norm = `fps=${FPS},scale=1440:900,setsar=1,format=yuv420p`;
  const parts = [`[1:v]${norm}[v0]`];
  segments.forEach((s, i) => parts.push(`[0:v]${s.filter},${norm}[v${i + 1}]`));
  const labels = Array.from({ length: segments.length + 1 }, (_, i) => `[v${i}]`).join("");
  parts.push(`${labels}concat=n=${segments.length + 1}:v=1:a=0[out]`);
  return parts.join(";");
}

async function ffmpegBinary() {
  const probe = spawnSync("ffmpeg", ["-version"], { stdio: "ignore", shell: true });
  if (probe.status === 0) return "ffmpeg";
  const { default: staticPath } = await import("ffmpeg-static");
  if (!staticPath) throw new Error("no ffmpeg on PATH and ffmpeg-static has no binary here");
  return staticPath;
}

function run(bin, args) {
  const r = spawnSync(bin, args, { stdio: ["ignore", "ignore", "inherit"] });
  if (r.status !== 0) throw new Error(`ffmpeg failed (exit ${r.status}): ${args.join(" ")}`);
}

async function renderTitle(pngPath, target) {
  const { chromium } = await import("@playwright/test");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const url = new URL("../demo/title.html", import.meta.url);
    url.searchParams.set("target", target);
    await page.goto(url.href);
    await page.screenshot({ path: pngPath });
  } finally {
    await browser.close();
  }
}

async function main() {
  const marksPath = new URL("marks.json", OUT_DIR);
  const recording = new URL("recording.webm", OUT_DIR);
  if (!existsSync(marksPath) || !existsSync(recording)) {
    throw new Error("missing var/demo/marks.json or recording.webm: run `npm run demo` first");
  }
  const marksFile = JSON.parse(await readFile(marksPath, "utf-8"));
  assertComplete(marksFile);
  const segments = buildSegments(marksFile.marks);
  const bin = await ffmpegBinary();
  await mkdir(OUT_DIR, { recursive: true });
  const titlePng = fileURLToPath(new URL("title.png", OUT_DIR));
  await renderTitle(titlePng, marksFile.target ?? "scripted");
  const mp4 = fileURLToPath(new URL("demo.mp4", OUT_DIR));
  const { tmp: mp4Tmp } = outputPaths(mp4);
  try {
    run(bin, [
      "-y",
      "-i",
      fileURLToPath(recording),
      "-loop",
      "1",
      "-t",
      String(TITLE_SECONDS),
      "-i",
      titlePng,
      "-filter_complex",
      buildFilterComplex(segments),
      "-map",
      "[out]",
      "-c:v",
      "libx264",
      "-pix_fmt",
      "yuv420p",
      "-preset",
      "medium",
      "-crf",
      "20",
      "-movflags",
      "+faststart",
      mp4Tmp,
    ]);
    await rename(mp4Tmp, mp4);
  } catch (e) {
    await rm(mp4Tmp, { force: true });
    throw e;
  }
  // Poster: the answer scene (4) halfway through, from the untouched recording.
  const answer = marksFile.marks.find((m) => m.scene === 4) ?? marksFile.marks[0];
  const posterAt = (answer.start_s + answer.end_s) / 2;
  const poster = new URL("docs/evidence/demo-poster.png", ROOT);
  const posterTmp = fileURLToPath(new URL("poster.png", OUT_DIR));
  run(bin, [
    "-y",
    "-ss",
    String(posterAt),
    "-i",
    fileURLToPath(recording),
    "-frames:v",
    "1",
    "-update",
    "1",
    posterTmp,
  ]);
  await copyFile(posterTmp, poster);
  const secs = estimateSeconds(segments);
  console.log(`wrote ${mp4} (${Math.round(secs)} s) and ${fileURLToPath(poster)}`);
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  main().catch((e) => {
    console.error(String(e.message ?? e));
    process.exit(1);
  });
}
