export interface SseFrame {
  event: string;
  data: string;
}

/** Turn one block of lines (no blank line) into a frame, or null for comment-only blocks. */
function toFrame(block: string): SseFrame | null {
  let event = "message";
  const data: string[] = [];
  let seen = false;
  for (const line of block.split(/\r\n|\n|\r/)) {
    if (line === "" || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") {
      event = value;
      seen = true;
    } else if (field === "data") {
      data.push(value);
      seen = true;
    }
  }
  return seen ? { event, data: data.join("\n") } : null;
}

/**
 * WHATWG server-sent-events framing over already-decoded text chunks. Events end at a blank
 * line (`\n\n` or `\r\n\r\n`); a partial event left when the stream ends is dropped.
 */
export async function* parseSse(chunks: AsyncIterable<string>): AsyncGenerator<SseFrame> {
  let buffer = "";
  for await (const chunk of chunks) {
    buffer += chunk;
    for (;;) {
      const match = /\r?\n\r?\n/.exec(buffer);
      if (!match) break;
      const block = buffer.slice(0, match.index);
      buffer = buffer.slice(match.index + match[0].length);
      const frame = toFrame(block);
      if (frame) yield frame;
    }
  }
}
