// The card's own elements: what is kept, changed and rebuilt between updates.

import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";

import { FakeElement, install } from "./fake-dom.mjs";

install();
await import(
  "../../custom_components/storzandbickel_ble/frontend/storzandbickel-card.js"
);

const NOW = Date.parse("2026-11-17T12:00:00Z");
const CLIMATE = "climate.crafty";

const entities = Object.fromEntries(
  [
    [CLIMATE, null],
    ["binary_sensor.crafty_ready", "ready"],
    ["sensor.crafty_battery", "battery"],
    ["button.crafty_find", "find"],
    ["sensor.crafty_off_at", "auto_off_at"],
  ].map(([entity_id, translation_key]) => [
    entity_id,
    { entity_id, translation_key, device_id: "dev1", platform: "storzandbickel_ble" },
  ])
);

let calls;
let shared;

beforeEach(() => {
  // First, so the last test's elements stop the timers they started.
  document.body.replaceChildren();
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: NOW });
  calls = [];
  // As in Home Assistant, these stay the same from one `hass` to the next.
  shared = {
    entities,
    config: { unit_system: { temperature: "°C" } },
    localize: () => "",
    formatEntityState: (stateObj) => `<${stateObj.state}>`,
    formatEntityAttributeValue: (stateObj, name) => `<${stateObj.attributes[name]}>`,
    callService: (...call) => calls.push(call),
  };
});

/** `hass` with the heater on, at `current`, and `more` states on top. */
function hassAt(current, more = {}, attributes = {}) {
  const states = {
    [CLIMATE]: {
      state: "heat",
      attributes: {
        hvac_action: "heating",
        current_temperature: current,
        temperature: 185,
        min_temp: 40,
        max_temp: 210,
        ...attributes,
      },
    },
    "sensor.crafty_battery": { state: "82", attributes: {} },
    "button.crafty_find": { state: "unknown", attributes: {} },
    ...more,
  };
  return { ...shared, states };
}

const offAt = (state) => ({ "sensor.crafty_off_at": { state, attributes: {} } });

function newCard(hass, config = {}) {
  const card = document.createElement("storzandbickel-card");
  card.setConfig({ device_id: "dev1", ...config });
  card.hass = hass;
  document.body.append(card);
  return card;
}

/** A status row on a tile card for our climate entity. */
function newStatus(hass) {
  const row = document.createElement("storzandbickel-status");
  row.setConfig({});
  row.context = { entity_id: CLIMATE };
  row.hass = hass;
  document.body.append(row);
  return row;
}

const every = (node) => [node, ...node.children.flatMap(every)];
const one = (card, className) => card.shadowRoot.all(className)[0];
const texts = (card, className) =>
  card.shadowRoot.all(className).map((node) => node.text);

test("an update changes the same elements in place", () => {
  const card = newCard(hassAt(100));
  const before = every(card.shadowRoot);
  const fill = one(card, "bar").children[0];
  assert.equal(fill.style.width, "41%");
  assert.equal(one(card, "current").text, "100°C");

  card.hass = hassAt(150);
  assert.deepEqual(every(card.shadowRoot).length, before.length);
  every(card.shadowRoot).forEach((node, index) => assert.equal(node, before[index]));
  assert.equal(fill.style.width, "76%");
  assert.equal(one(card, "bar").getAttribute("aria-valuenow"), "76");
  assert.equal(one(card, "current").text, "150°C");
});

test("a click lands when an update comes between press and release", () => {
  const card = newCard(hassAt(100));
  const heat = one(card, "toggle");
  const find = card.shadowRoot.all("extra")[1];
  assert.equal(find.text, "Find device");
  // An update that also adds an item to the row Find is in.
  card.hass = hassAt(150, offAt("2026-11-17T12:10:00+00:00"));
  assert.deepEqual(texts(card, "extra"), ["Auto-off in 10 min", "<82>", "Find device"]);
  assert.ok(heat.isConnected && find.isConnected);
  heat.click();
  find.click();
  assert.deepEqual(calls, [
    ["climate", "set_hvac_mode", { entity_id: CLIMATE, hvac_mode: "off" }],
    ["button", "press", { entity_id: "button.crafty_find" }],
  ]);
});

test("a button acts on the state it shows now, not the one it was built with", () => {
  const card = newCard(hassAt(100));
  const heat = one(card, "toggle");
  const hass = hassAt(100);
  hass.states[CLIMATE].state = "off";
  card.hass = hass;
  assert.equal(heat.getAttribute("aria-pressed"), "false");
  heat.click();
  assert.equal(calls[0][2].hvac_mode, "heat");
});

test("the keyboard focus stays while the target is stepped", () => {
  const card = newCard(hassAt(100));
  const plus = card.shadowRoot.all("step")[1];
  plus.focus();
  plus.click();
  plus.click();
  assert.equal(document.activeElement, plus);
  assert.equal(one(card, "value").text, "187°C");
  mock.timers.tick(600);
  assert.deepEqual(calls, [
    ["climate", "set_temperature", { entity_id: CLIMATE, temperature: 187 }],
  ]);
});

test("rows follow the presets, lists and air button", () => {
  const card = newCard(hassAt(100), {
    preset_lists: [
      { name: "Flavor", presets: [175, 185] },
      { name: "Clouds", presets: [185, 200] },
    ],
  });
  const [flavor, clouds] = card.shadowRoot.all("list");
  const shared185 = card.shadowRoot.all("preset")[1];
  assert.deepEqual(texts(card, "preset"), ["175°", "185°"]);
  clouds.focus();
  clouds.click();
  assert.deepEqual(texts(card, "preset"), ["185°", "200°"]);
  assert.equal(card.shadowRoot.all("preset")[0], shared185);
  assert.equal(document.activeElement, clouds);
  assert.equal(flavor.getAttribute("aria-selected"), "false");

  const heat = one(card, "toggle");
  card.hass = hassAt(100, {}, { fan_modes: ["off", "on"], fan_mode: "off" });
  assert.deepEqual(texts(card, "toggle"), ["Heat", "Air"]);
  assert.equal(one(card, "toggle"), heat);

  // A row with nothing in it is gone, and comes back in its place.
  card.setConfig({ device_id: "dev1", hide_presets: true });
  assert.equal(one(card, "presets"), undefined);
  assert.equal(one(card, "lists"), undefined);
  card.setConfig({ device_id: "dev1" });
  assert.deepEqual(
    card._card.children.map((row) => row.className),
    ["header", "readout", "bar", "buttons", "presets", "extras"]
  );
});

/** Count how often `element` goes on to work out what to draw. */
function countUpdates(element) {
  const update = element._update;
  const count = { updates: 0 };
  element._update = function () {
    count.updates += 1;
    return update.call(this);
  };
  return count;
}

for (const [name, create] of [
  ["card", newCard],
  ["status row", newStatus],
]) {
  test(`the ${name} does nothing when somebody else's state changes`, () => {
    let scans = 0;
    shared.entities = new Proxy(entities, {
      ownKeys(target) {
        scans += 1;
        return Reflect.ownKeys(target);
      },
    });
    const hass = hassAt(100);
    const element = create(hass);
    // The first `hass` is always new to it.
    element.hass = hass;
    const count = countUpdates(element);
    for (let other = 0; other < 5; other += 1) {
      element.hass = {
        ...hass,
        states: { ...hass.states, "light.hall": { state: String(other) } },
      };
    }
    assert.equal(count.updates, 0);
    assert.equal(scans, 1);
    element.hass = hassAt(120);
    assert.equal(count.updates, 1);
    assert.equal(scans, 1);
  });

  test(`the ${name} counts down by itself, until it leaves the page`, () => {
    const element = create(hassAt(100, offAt("2026-11-17T12:10:00+00:00")));
    const item = () =>
      element.shadowRoot
        .all(name === "card" ? "extra" : "item")
        .map((node) => node.text)
        .find((text) => text.startsWith("Auto-off"));
    assert.equal(item(), "Auto-off in 10 min");
    mock.timers.tick(60_000);
    assert.equal(item(), "Auto-off in 9 min");
    element.remove();
    assert.equal(element._tick, undefined);
  });

  test(`the ${name} redraws in a new language`, () => {
    const hass = hassAt(100);
    const element = create(hass);
    element.hass = {
      ...hass,
      localize: (key) => (key.endsWith("button.find.name") ? "Gerät finden" : ""),
    };
    assert.match(element.shadowRoot.text, /Gerät finden/);
  });
}

test("the card redraws in a new unit", () => {
  const hass = hassAt(100);
  const card = newCard(hass);
  card.hass = { ...hass, config: { unit_system: { temperature: "°F" } } };
  assert.equal(one(card, "current").text, "100°F");
});

test("a target that is never confirmed is given up on any later update", () => {
  const hass = hassAt(100);
  const card = newCard(hass);
  card.shadowRoot.all("preset")[0].click();
  assert.equal(one(card, "value").text, "175°C");
  mock.timers.tick(1);
  assert.equal(calls.length, 1);
  mock.timers.tick(8001);
  card.hass = { ...hass };
  assert.equal(one(card, "value").text, "185°C");
});

test("a missing device is explained, and drawn once it is there", () => {
  const card = newCard({ ...hassAt(100), entities: {} });
  assert.equal(one(card, "message").text, "Choose a Storz & Bickel device");
  card.hass = { ...hassAt(100), entities: {}, localize: () => "Nicht gefunden" };
  assert.equal(one(card, "message").text, "Nicht gefunden");
  card.hass = hassAt(100);
  assert.equal(one(card, "message"), undefined);
  assert.equal(one(card, "current").text, "100°C");
});

test("the status row keeps its buttons as the device gets ready", () => {
  const row = newStatus(hassAt(180));
  const before = row.shadowRoot.all("item");
  assert.equal(before[0].text, "<heating>");
  row.hass = hassAt(185, {
    "binary_sensor.crafty_ready": { state: "on", attributes: {} },
  });
  const after = row.shadowRoot.all("item");
  after.forEach((button, index) => assert.equal(button, before[index]));
  assert.equal(after[0].text, "Ready");
  assert.equal(after[0].title, "Ready");

  // Its click opens the entity it shows now, and stays out of the tile card.
  const opened = [];
  row.addEventListener("hass-more-info", (event) => opened.push(event.detail.entityId));
  after[0].click();
  assert.deepEqual(opened, ["binary_sensor.crafty_ready"]);
  assert.ok(row instanceof FakeElement);
});
