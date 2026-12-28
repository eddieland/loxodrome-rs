// A new headless process, controlled over two private pipes. No server,
// profile reuse, open ports or browser automation package.
import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { readFileSync } from "node:fs";
import { observe } from "./observe.mjs";

const bytes = path => readFileSync(path).toString("base64");
const source = path => "data:text/javascript;base64," + bytes(path);

export async function chromium(dir, schema, groups) {
  const executable = process.env.CHROMIUM ?? ["chromium", "google-chrome", "chromium-browser"]
    .find(cmd => spawnSync(cmd, ["--version"]).status === 0);
  if (!executable) throw new Error("Set CHROMIUM to the Chromium executable");
  const child = spawn(executable, [
    "--headless", "--remote-debugging-pipe", "--disable-dev-shm-usage",
    "--disable-background-networking", "--disable-extensions", "--disable-gpu",
    "--no-first-run", "--user-data-dir=" + dir,
    ...(process.env.CHROMIUM_NO_SANDBOX === "1" ? ["--no-sandbox"] : []),
    "about:blank",
  ], {
    stdio: ["ignore", "ignore", "pipe", "pipe", "pipe"],
    env: { ...process.env, XDG_CONFIG_HOME: dir, XDG_CACHE_HOME: dir },
  });
  let why = "";
  child.stderr.on("data", text => { why = (why + text).slice(-1000); });
  child.on("error", error => { why = error.message; });
  const done = once(child, "exit").catch(() => {});
  const command = pipe(child);
  try {
    const { targetId } = await command("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await command("Target.attachToTarget", { targetId, flatten: true });
    const evaluate = async expression => {
      const { result, exceptionDetails } = await command("Runtime.evaluate",
        { expression, returnByValue: true, awaitPromise: true }, sessionId);
      if (exceptionDetails) throw new Error(result.description ?? exceptionDetails.text);
      return result.value;
    };
    const engine = bytes(process.env.LOX_TEST_ENGINE ?? "page/engine.wasm");
    const page = [source("page/core.mjs"), source("page/rules.mjs"), engine, schema];
    await evaluate(`(${load})(...${JSON.stringify(page)}, ${observe})`);
    const results = [];
    for (const { path, cases, other, check } of groups) {
      let wasm;
      try {
        wasm = bytes(path);
      } catch (error) {
        results.push(...cases.map(() => ({ error: error.message })));
        continue;
      }
      const batch = await evaluate(`run("${wasm}", ${JSON.stringify(cases)}, "${other ? bytes(other) : ""}", ${Boolean(check)})`);
      results.push(...batch);
    }
    return results;
  } catch (error) {
    throw new Error(`${error.message}\n${why}`);
  } finally {
    const stop = setTimeout(() => child.kill("SIGKILL"), 5_000);
    if (child.pid && child.exitCode === null && child.signalCode === null) {
      await command("Browser.close").catch(() => {});
    }
    await done;
    clearTimeout(stop);
  }
}

// A command and its reply are NUL-terminated JSON. Only one outstanding
// request at a time. Discard asynchronous events between replies.
function pipe(child) {
  const [, , , send, receive] = child.stdio;
  const replies = receive.setEncoding("utf8")[Symbol.asyncIterator]();
  send.on("error", () => {}); // The end of the reply stream reports process failure.
  let buffer = "", id = 0;
  return async (method, params, sessionId) => {
    const timeout = setTimeout(() => child.kill("SIGKILL"), 60_000);
    try {
      send.write(JSON.stringify({ id: ++id, method, params, sessionId }) + "\0");
      for (;;) {
        const end = buffer.indexOf("\0");
        if (end === -1) {
          const next = await replies.next();
          if (next.done) throw new Error("Chromium closed its pipe during " + method);
          buffer += next.value;
          continue;
        }
        const response = JSON.parse(buffer.slice(0, end));
        buffer = buffer.slice(end + 1);
        if (response.id !== id) continue;
        if (response.error) throw new Error(response.error.message);
        return response.result;
      }
    } finally {
      clearTimeout(timeout);
    }
  };
}

// This function runs in Chromium. Import the actual page modules verbatim
// and give the shared observer their bindings in this realm.
async function load(coreURL, rulesURL, engine, schema, observe) {
  const { loadCore } = await import(coreURL);
  const page = await import(rulesURL);
  const { Rule, openMap } = page;
  const bytes = text => Uint8Array.fromBase64 ? Uint8Array.fromBase64(text)
    : Uint8Array.from(atob(text), x => x.charCodeAt(0));
  const core = await loadCore(bytes(engine));
  globalThis.run = (module, cases, extra, check) => {
    let rule, other, current = "";
    try {
      rule = new Rule(core, schema, bytes(module));
      if (check) {
        const wrong = rule.check();
        if (wrong.length) return cases.map(() => ({ refused: true, error: wrong.join("\n") }));
      }
      if (extra) other = new Rule(core, schema, bytes(extra));
      return cases.map(({ park, profile }) => {
        try {
          if (current !== profile) {
            rule.lay({ profile });
            current = profile;
          }
          const map = openMap(core, schema, park);
          try {
            if (other) return { report: page.report(core, [rule, other], profile, [], { recordPasses: true }) };
            return observe(core, rule, profile, page);
          } finally {
            core.drop_map(map);
          }
        } catch (error) {
          return { error: error.message };
        }
      });
    } catch (error) {
      return cases.map(() => ({ refused: true, error: error.message }));
    } finally {
      other?.close();
      rule?.close();
    }
  };
}
