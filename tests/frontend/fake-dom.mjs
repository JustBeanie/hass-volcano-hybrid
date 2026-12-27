// The small part of the DOM the card uses, so its elements can be tested with
// Node alone. It keeps track of which elements are in the tree and which one
// has the focus; styles are only stored, so animation needs a real browser.

const attributeOf = (name) => name.replace(/^data-/, "");

export class FakeElement extends EventTarget {
  constructor(tag = "") {
    super();
    this.tag = tag;
    this.children = [];
    this.className = "";
    this.dataset = {};
    this.attributes = {};
    this.parentNode = null;
    this.style = {
      setProperty(name, value) {
        this[name] = value;
      },
    };
  }

  get lastElementChild() {
    return this.children.at(-1) ?? null;
  }

  get isConnected() {
    return this === document.body || Boolean(this.parentNode?.isConnected);
  }

  attachShadow() {
    this.shadowRoot = new FakeElement("#shadow-root");
    this.shadowRoot.parentNode = this;
    return this.shadowRoot;
  }

  getAttribute(name) {
    return this.attributes[name] ?? null;
  }

  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name.startsWith("data-")) this.dataset[attributeOf(name)] = String(value);
  }

  insertBefore(node, before) {
    node.remove();
    const index = before ? this.children.indexOf(before) : this.children.length;
    this.children.splice(index, 0, node);
    node.parentNode = this;
    node.connectedCallback?.();
  }

  append(...nodes) {
    for (const node of nodes) this.insertBefore(node, null);
  }

  replaceChildren(...nodes) {
    for (const child of [...this.children]) child.remove();
    this.append(...nodes);
  }

  remove() {
    if (!this.parentNode) return;
    // As in a browser, an element that leaves the page loses the focus.
    if (this.contains(document.activeElement)) document.activeElement = null;
    const { children } = this.parentNode;
    children.splice(children.indexOf(this), 1);
    this.parentNode = null;
    this.disconnectedCallback?.();
  }

  contains(node) {
    for (let at = node; at; at = at.parentNode) if (at === this) return true;
    return false;
  }

  focus() {
    document.activeElement = this;
  }

  click() {
    if (!this.disabled) this.onclick?.({ stopPropagation() {} });
  }

  /** Every element below this one with the class, in order. */
  all(className) {
    return this.children.flatMap((child) => [
      ...(child.className.split(" ").includes(className) ? [child] : []),
      ...child.all(className),
    ]);
  }

  /** The text of the element and everything in it. */
  get text() {
    return (this.textContent ?? "") + this.children.map((child) => child.text).join("");
  }
}

const elements = new Map();

/** Put the fakes where the card looks for the browser's own. */
export function install() {
  globalThis.HTMLElement = FakeElement;
  globalThis.window = globalThis;
  globalThis.document = {
    activeElement: null,
    createElement: (tag) =>
      elements.has(tag) ? new (elements.get(tag))() : new FakeElement(tag),
  };
  document.body = new FakeElement("body");
  globalThis.customElements = {
    get: (name) => elements.get(name),
    define: (name, type) => elements.set(name, type),
  };
}
