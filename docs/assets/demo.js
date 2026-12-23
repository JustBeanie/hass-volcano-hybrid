// The real dashboard card with a browser-only, in-memory Home Assistant fixture.
import "./storzandbickel-card.js";

const mount = document.querySelector("#card-mount");
const status = document.querySelector("#demo-status");
let card;
const climate = "climate.preview";
const ready = "binary_sensor.preview_ready";
const entry = { platform: "storzandbickel_ble", device_id: "preview" };
let timer;
let state;

// In Home Assistant these glyphs are provided by the app shell.
class PreviewIcon extends HTMLElement {
  connectedCallback() {
    this.setAttribute("aria-hidden", "true");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "20");
    svg.setAttribute("height", "20");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "2");
    path.setAttribute("stroke-linecap", "round");
    const shapes = {
      "mdi:fire": "M6 20c-6-6 6-10 0-16 M12 20c-6-6 6-10 0-16 M18 20c-6-6 6-10 0-16",
      "mdi:fan": "M12 12Q2 1 12 2Q17 2 12 12Q23 2 22 12Q22 17 12 12Q22 23 12 22Q7 22 12 12Q1 22 2 12Q2 7 12 12",
    };
    path.setAttribute("d", shapes[this.icon] || "M5 19a10 10 0 1 1 14 0M12 14l5-7");
    svg.append(path);
    this.replaceChildren(svg);
    this.style.display = "inline-flex";
  }
}
customElements.define("ha-icon", PreviewIcon);
customElements.define("ha-state-icon", class extends PreviewIcon {});

const hass = {
  config: { unit_system: { temperature: "°F" } },
  entities: {
    [climate]: { ...entry, entity_id: climate },
    [ready]: { ...entry, entity_id: ready, translation_key: "ready" },
  },
  localize: (key) => key === "component.storzandbickel_ble.entity.switch.fan.name" ? "Fan" : undefined,
  formatEntityState: () => "Off",
  formatEntityAttributeValue: () => state.current > state.target ? "Cooling" : "Heating",
  callService(_domain, service, data) {
    if (service === "set_hvac_mode") state.mode = data.hvac_mode;
    if (service === "set_fan_mode") state.fan = data.fan_mode;
    if (service === "set_temperature") state.target = data.temperature;
    render();
  },
};

function render() {
  clearTimeout(timer);
  const heating = state.mode === "heat";
  const goal = heating ? state.target : 72;
  const reached = heating && state.current === state.target;
  card.hass = {
    ...hass,
    states: {
      [climate]: {
        state: state.mode,
        attributes: {
          current_temperature: state.current,
          temperature: state.target,
          fan_modes: ["off", "on"],
          fan_mode: state.fan,
          hvac_action: heating ? "heating" : undefined,
        },
      },
      [ready]: { state: reached ? "on" : "off" },
    },
  };
  status.textContent = reached ? "Demo · Ready" : heating ? "Demo · Adjusting" : "Demo · Heat off";
  if (goal !== state.current) {
    timer = setTimeout(() => {
      state.current += Math.max(-9, Math.min(9, goal - state.current));
      render();
    }, 400);
  }
}

function reset() {
  state = { current: 250, target: 365, mode: "heat", fan: "off" };
  // Replacing the instance also cancels any pending, debounced target change.
  card = document.createElement("storzandbickel-card");
  card.setConfig({ device_id: "preview", name: "Volcano Hybrid" });
  mount.replaceChildren(card);
  render();
}
mount.addEventListener("hass-more-info", () => {
  status.textContent = "Demo · No device connected";
});
document.querySelector("#demo-reset").addEventListener("click", reset);
reset();
document.querySelector(".demo-tools").hidden = false;
