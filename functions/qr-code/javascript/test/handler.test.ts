import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

import { getLogger, HandlerResponse, type HandlerContext } from "nanofaas-function-sdk";

import { handleQRCode } from "../src/handler.js";

const context: HandlerContext = { executionId: "test", logger: getLogger("qr-code.test"), signal: new AbortController().signal, isColdStart: false };
const fixture = JSON.parse(await readFile("../tests/correctness.json", "utf8"));

for (const { name, input, expected, expectedStatusCode } of fixture.cases) {
    test(name, async () => {
        const result = await handleQRCode(context, { input });
        assert.ok(result instanceof HandlerResponse);
        assert.equal(result.statusCode, expectedStatusCode);
        if (expectedStatusCode !== 200) {
            assert.deepEqual(result.output, expected);
            return;
        }
        assert.equal(result.headers["Content-Type"], "image/png");
        assert.equal(result.encoding, "base64");
        const png = Buffer.from(result.output as string, "base64");
        assert.deepEqual(png.subarray(0, 8), Buffer.from("89504e470d0a1a0a", "hex"));
        assert.equal(png.toString("ascii", 12, 16), "IHDR");
        assert.equal(png.readUInt32BE(16), input.size ?? 256);
        assert.equal(png.readUInt32BE(20), input.size ?? 256);
    });
}
