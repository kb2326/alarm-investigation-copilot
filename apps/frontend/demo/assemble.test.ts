// @vitest-environment node
import { describe, expect, it } from "vitest";
// @ts-expect-error plain ESM script, no type declarations
import { assertComplete, buildSegments, outputPaths } from "../scripts/assemble-demo.mjs";

interface Segment {
  scene: number;
  start: number;
  end: number;
  speed: number;
  filter: string;
}

const marks = [
  { scene: 1, start_s: 0, end_s: 8, kind: "show" },
  { scene: 3, start_s: 8, end_s: 68, kind: "wait" },
  { scene: 4, start_s: 68, end_s: 90, kind: "show" },
  { scene: 7, start_s: 90, end_s: 98, kind: "wait" },
];

describe("buildSegments", () => {
  it("returns trim and setpts segments in order, covering the recording", () => {
    const segs: Segment[] = buildSegments(marks, 4);
    expect(segs.map((s) => s.scene)).toEqual([1, 3, 4, 7]);
    expect(segs[0]?.start).toBe(0);
    expect(segs.at(-1)?.end).toBe(98);
    expect(segs[1]?.speed).toBe(4);
    expect(segs[1]?.filter).toBe("trim=start=8:end=68,setpts=0.25*(PTS-STARTPTS)");
  });

  it("keeps wait segments of 10 s or less in real time", () => {
    const segs: Segment[] = buildSegments(marks, 4);
    const short = segs.find((s) => s.scene === 7);
    expect(short?.speed).toBe(1);
    expect(short?.filter).toBe("trim=start=90:end=98,setpts=1*(PTS-STARTPTS)");
  });

  it("fills a gap between marks with a real-time segment", () => {
    const segs: Segment[] = buildSegments(
      [
        { scene: 1, start_s: 0, end_s: 5, kind: "show" },
        { scene: 2, start_s: 7, end_s: 9, kind: "show" },
      ],
      4,
    );
    expect(segs).toHaveLength(3);
    expect(segs[1]).toMatchObject({ start: 5, end: 7, speed: 1 });
  });
});

describe("assertComplete", () => {
  it("demo assemble refuses partial takes", () => {
    expect(() => assertComplete({ complete: false, marks: [] })).toThrow(/scene 8/);
  });

  it("accepts a complete take", () => {
    expect(() => assertComplete({ complete: true, marks })).not.toThrow();
  });
});

describe("overlap and output paths", () => {
  it("never emits the same footage twice when marks overlap", () => {
    const segs: Segment[] = buildSegments(
      [
        { scene: 7, start_s: 0, end_s: 20, kind: "show" },
        { scene: 7, start_s: 10, end_s: 15, kind: "wait" },
        { scene: 7, start_s: 15, end_s: 30, kind: "show" },
      ],
      4,
    );
    const total = segs.reduce((n, s) => n + (s.end - s.start), 0);
    expect(total).toBe(30);
    for (let i = 1; i < segs.length; i++)
      expect(segs[i]?.start).toBeGreaterThanOrEqual(segs[i - 1]?.end ?? 0);
  });

  it("writes to a temp path next to the final file", () => {
    expect(outputPaths("/x/var/demo/demo.mp4")).toEqual({
      tmp: "/x/var/demo/demo.tmp.mp4",
      final: "/x/var/demo/demo.mp4",
    });
  });
});
