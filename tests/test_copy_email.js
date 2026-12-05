const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../assets/site.js"), "utf8");

function setup(clipboard) {
  const button = {
    hidden: true,
    addEventListener(type, handler) { this[type] = handler; },
  };
  const status = { textContent: "" };
  const email = { textContent: "  another@example.org  " };
  const navigation = { addEventListener() {} };
  const document = {
    documentElement: { classList: { add() {} } },
    querySelector(selector) {
      return {
        ".menu-toggle": { addEventListener() {} },
        "#navigation": navigation,
        ".nav-services": {},
        ".copy-email": button,
        ".contact-email a": email,
        ".copy-email-status": status,
      }[selector];
    },
    addEventListener() {},
  };
  vm.runInNewContext(script, { document, navigator: { clipboard } });
  return { button, status };
}

test("copies the visible address only after activation and announces confirmed success", async () => {
  let resolveWrite;
  const writes = [];
  const { button, status } = setup({
    writeText(value) {
      writes.push(value);
      return new Promise(resolve => { resolveWrite = resolve; });
    },
  });
  assert.equal(button.hidden, false);
  assert.deepEqual(writes, []);
  const result = button.click();
  assert.deepEqual(writes, ["another@example.org"]);
  assert.equal(status.textContent, "");
  resolveWrite();
  await result;
  assert.equal(status.textContent, "E-Mail-Adresse kopiert.");
});

for (const [name, clipboard] of [
  ["unavailable", undefined],
  ["rejected", { writeText: () => Promise.reject(new Error("denied")) }],
]) {
  test(`instructs manual copying when clipboard access is ${name}`, async () => {
    const { button, status } = setup(clipboard);
    await button.click();
    assert.equal(status.textContent, "Bitte die sichtbare E-Mail-Adresse markieren und manuell kopieren.");
  });
}

test("an older clipboard result cannot overwrite the latest result", async () => {
  let rejectFirst;
  let calls = 0;
  const { button, status } = setup({
    writeText() {
      calls++;
      return calls === 1 ? new Promise((resolve, reject) => { rejectFirst = reject; }) : Promise.resolve();
    },
  });
  const first = button.click();
  await button.click();
  rejectFirst(new Error("denied"));
  await first;
  assert.equal(status.textContent, "E-Mail-Adresse kopiert.");
});
