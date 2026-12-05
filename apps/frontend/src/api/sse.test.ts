import { parseSse } from "./sse";

async function* from(chunks: string[]): AsyncGenerator<string> {
  for (const c of chunks) yield c;
}

async function collect(chunks: string[]) {
  const out: { event: string; data: string }[] = [];
  for await (const e of parseSse(from(chunks))) out.push(e);
  return out;
}

describe("parseSse", () => {
  it("splits events across chunk boundaries", async () => {
    const got = await collect([
      "event: plan\nda",
      'ta: {"a":1}\n',
      "\nevent: answer\ndata: {}\n\n",
    ]);
    expect(got).toEqual([
      { event: "plan", data: '{"a":1}' },
      { event: "answer", data: "{}" },
    ]);
  });

  it("several events in one chunk", async () => {
    const got = await collect(["event: a\ndata: 1\n\nevent: b\ndata: 2\n\nevent: c\ndata: 3\n\n"]);
    expect(got.map((e) => e.event)).toEqual(["a", "b", "c"]);
  });

  it("CRLF framing", async () => {
    const got = await collect(["event: a\r\ndata: 1\r\n\r\nevent: b\r\ndata: 2\r\n\r\n"]);
    expect(got).toEqual([
      { event: "a", data: "1" },
      { event: "b", data: "2" },
    ]);
  });

  it("joins multiple data lines with a newline", async () => {
    const got = await collect(["event: a\ndata: x\ndata: y\n\n"]);
    expect(got).toEqual([{ event: "a", data: "x\ny" }]);
  });

  it("ignores comments and drops a trailing partial event", async () => {
    const got = await collect([": keep-alive\n\nevent: a\ndata: 1\n\nevent: b\ndata: 2"]);
    expect(got).toEqual([{ event: "a", data: "1" }]);
  });
});
