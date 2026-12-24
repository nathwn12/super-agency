import { test } from "node:test";
import assert from "node:assert/strict";
import { greeting } from "../src/index.js";

test("smoke", () => assert.equal(greeting(), "hello from demo"));
