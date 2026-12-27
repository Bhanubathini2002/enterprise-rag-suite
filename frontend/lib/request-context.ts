import { AsyncLocalStorage } from "node:async_hooks";

/** Per-request context captured in the runtime route (real client IP). */
export const requestContext = new AsyncLocalStorage<{ clientIp?: string }>();
