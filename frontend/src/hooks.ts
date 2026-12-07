import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type Command } from "./api";
export function useResource<T>(
  load: () => Promise<T>,
  key: string,
  poll: (data: T) => boolean = () => false,
) {
  const [state, setState] = useState<{
    data?: T;
    error?: unknown;
    loading: boolean;
  }>({ loading: true });
  const [version, setVersion] = useState(0);
  const loader = useRef(load);
  loader.current = load;
  const polling = useRef(poll);
  polling.current = poll;
  useEffect(() => {
    let disposed = false,
      inFlight = false,
      timer: ReturnType<typeof setTimeout> | undefined,
      last: T | undefined;
    setState({ loading: true });
    async function tick() {
      if (disposed || inFlight || document.visibilityState === "hidden") return;
      inFlight = true;
      try {
        const data = await loader.current();
        last = data;
        if (!disposed) setState({ data, loading: false });
      } catch (error) {
        if (!disposed) setState({ data: last, error, loading: false });
      } finally {
        inFlight = false;
        if (!disposed && (!last || polling.current(last)))
          timer = setTimeout(tick, 2000);
      }
    }
    const visible = () => {
      clearTimeout(timer);
      if (
        document.visibilityState !== "hidden" &&
        (!last || polling.current(last))
      )
        void tick();
    };
    document.addEventListener("visibilitychange", visible);
    void tick();
    return () => {
      disposed = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [key, version]);
  return { ...state, refresh: useCallback(() => setVersion((v) => v + 1), []) };
}
// Keep an unresolved command in session memory across page navigation. Never persist it.
type CommandState = {
  command: Command | null;
  pending: boolean;
  error?: unknown;
  listeners: Set<() => void>;
};
const commands = new Map<string, CommandState>();
export function clearCommands() {
  commands.clear();
}
export function useCommand<T>(
  scope: string,
  send: (command: Command) => Promise<T>,
  success: (value: T) => void,
) {
  const [state] = useState<CommandState>(
    () =>
      commands.get(scope) ?? {
        command: null,
        pending: false,
        listeners: new Set(),
      },
  );
  const [, render] = useState(0);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    const changed = () => render((v) => v + 1);
    state.listeners.add(changed);
    return () => {
      mounted.current = false;
      state.listeners.delete(changed);
    };
  }, [state]);
  const notify = () => state.listeners.forEach((listener) => listener());
  const execute = async (next?: Command) => {
    if (state.pending) return;
    if (state.command && next && state.command.key !== next.key) return;
    const selected = state.command ?? next;
    if (!selected) return;
    state.command = selected;
    state.pending = true;
    state.error = undefined;
    commands.set(scope, state);
    notify();
    try {
      const value = await send(selected);
      state.command = null;
      if (commands.get(scope) === state) commands.delete(scope);
      if (mounted.current) success(value);
    } catch (error) {
      state.error = error;
      if (error instanceof ApiError && !error.uncertain) {
        state.command = null;
        if (commands.get(scope) === state) commands.delete(scope);
      }
    } finally {
      state.pending = false;
      notify();
    }
  };
  return {
    execute,
    pending: state.pending,
    error: state.error,
    uncertain: !!state.error && state.command !== null,
  };
}
export function useRoute() {
  const read = () => window.location.hash.slice(1) || "/agents";
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onHash = () => {
      setRoute(read());
      window.scrollTo?.(0, 0);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  return route;
}
export function navigate(path: string) {
  window.location.hash = path;
}
