// The engine in a browser: WebAssembly, and a few calls with texts. No dependencies.

const encoder = new TextEncoder();
const decoder = new TextDecoder();
const HEADER = 8;
const TEXTS = ["text_alloc", "text_free", "text_call", "text_measures", "text_inspect", "text_digest"];

/**
 * Start the core from the bytes of its WebAssembly. Gives its functions, `call` for texts, and `measures` for the layout
 * of a schema and the bytes of a module.
 */
export async function loadCore(bytes) {
  const { instance } = await WebAssembly.instantiate(bytes, {});
  const core = instance.exports;

  const give = (given) => {
    // An address is a signed number here, and is negative past 2 GiB.
    const address = core.text_alloc(given.length) >>> 0;
    if (!address) throw new RangeError("the core has no memory left");
    new Uint8Array(core.memory.buffer).set(given, address);
    return [address, given.length];
  };
  const ask = (run, one, other, ...number) => {
    const given = [give(one), give(other)];
    const address = run(...given.flat(), ...number) >>> 0;
    for (const one of given) core.text_free(...one);
    const { buffer } = core.memory;
    const length = new DataView(buffer).getUint32(address, true);
    const said = decoder.decode(new Uint8Array(buffer, address + HEADER, length));
    core.text_free(address, length + HEADER);
    return said;
  };
  const call = (name, text, number) => ask(core.text_call, encoder.encode(name), encoder.encode(text), number);
  const measures = (schema, bytes) => ask(core.text_measures, encoder.encode(schema), new Uint8Array(bytes));
  // Words with nothing but numbers are the functions of the core themselves.
  const words = Object.entries(core).filter(([name, value]) => typeof value === "function" && !TEXTS.includes(name));
  const digest = (bytes) => ask(core.text_digest, new Uint8Array(), new Uint8Array(bytes));
  const api = { ...Object.fromEntries(words), call, measures, digest };
  if (core.text_inspect) api.inspect = (bytes) => ask(core.text_inspect, new Uint8Array(), new Uint8Array(bytes));
  return api;
}
