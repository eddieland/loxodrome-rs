// Optional, isolated CPU experiment. The regular tests do not need llama.cpp.
import { readFileSync, writeFileSync } from "node:fs"
import { resolve } from "node:path"
import type { Payload } from "../src/prompt.ts"

const { getLlama, LlamaCompletion, LlamaText, SpecialTokensText } = await import(process.env.LLAMA_MODULE ?? "node-llama-cpp")
const llama = await getLlama({ gpu: false, build: "never" })
try {
  const model = await llama.loadModel({ modelPath: resolve(process.env.GGUF ?? "tiny.gguf") })
  const context = await model.createContext({ contextSize: 2048, threads: 3 })
  const completion = new LlamaCompletion({ contextSequence: context.getSequence() })
  // Enforce syntax only. The model chooses all three answers and the citation.
  const grammar = await llama.createGrammar({ grammar: 'root ::= [YNU] [YNU] [YNU] " " [0-9] [0-9]? "T"?' })
  const rows: Payload[] = readFileSync(process.argv[2] ?? "test/requests.jsonl", "utf8").trim().split("\n").map(line => JSON.parse(line))
  const output: string[] = []
  for (const row of rows) {
    const answer = await completion.generateCompletion(LlamaText(
      new SpecialTokensText("<|user|>\n"), row.text.prompt, new SpecialTokensText("</s>\n<|assistant|>\n")
    ), { grammar, temperature: 0, maxTokens: 12 })
    output.push(answer)
    console.log(output.length, answer)
  }
  writeFileSync(process.argv[3] ?? "test/tiny90.txt", output.join("\n") + "\n")
} finally {
  await llama.dispose()
}
