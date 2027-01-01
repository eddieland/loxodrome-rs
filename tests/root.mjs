// Keep fixture and Makefile paths relative to the checkout on direct runs too.
import { fileURLToPath } from "node:url";

process.chdir(fileURLToPath(new URL("../", import.meta.url)));
