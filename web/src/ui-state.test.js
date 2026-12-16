import test from "node:test";
import assert from "node:assert/strict";
import { TOAST_LEVELS, createToast, appendToast } from "./ui-state.js";
test("four toast levels are supported", () => { assert.deepEqual(TOAST_LEVELS, ["success","warning","error","info"]); for (const level of TOAST_LEVELS) assert.equal(createToast(level,"x").level,level); });
test("unknown toast levels fall back to info", () => assert.equal(createToast("fatal","x").level,"info"));
test("stack caps size and prepends newest", () => { const old=[1,2,3].map(n=>createToast("info",String(n),String(n))); assert.deepEqual(appendToast(old,createToast("success","new","new"),3).map(x=>x.id),["new","1","2"]); });
