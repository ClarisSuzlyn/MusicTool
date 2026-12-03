// Shared client state + tiny event bus.
export const state = {
  boot: null,
  route: 'dashboard',
  params: {},
  jobs: [],
  selected: new Set(),
  lastJob: null,
  bootedAt: Date.now(),
};

export const bus = new EventTarget();

export function emit(name, detail) {
  bus.dispatchEvent(new CustomEvent(name, { detail }));
}

export function on(name, handler) {
  const wrapped = (event) => handler(event.detail);
  bus.addEventListener(name, wrapped);
  return () => bus.removeEventListener(name, wrapped);
}

export function setSelected(ids) {
  state.selected = new Set(ids);
  emit('selection', state.selected);
}
