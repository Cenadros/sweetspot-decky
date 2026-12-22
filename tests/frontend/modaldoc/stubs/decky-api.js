export const callable = (name) => (...args) => window.__api(name, args);
export const definePlugin = (f) => f;
export const addEventListener = () => {}, removeEventListener = () => {};
export const routerHook = { addRoute() {}, removeRoute() {}, addPatch() {}, removePatch() {} };
export const toaster = { toast() {} };
export const useQuickAccessVisible = () => true;
