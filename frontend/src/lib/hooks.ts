"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "./api";

export function useConfig() {
  return useQuery({ queryKey: ["config"], queryFn: api.config, staleTime: Infinity });
}

/** A policy version's content (immutable once published, so cache forever). */
export function usePolicyVersion(version: string | null | undefined) {
  const config = useConfig();
  const policyId = config.data?.policy_id;
  return useQuery({
    queryKey: ["policy", policyId, version],
    queryFn: () => api.version(policyId!, version!),
    enabled: Boolean(policyId && version),
    staleTime: version === "active" ? 5_000 : Infinity,
  });
}

/** Keyboard shortcuts, ignored while typing in a field. */
export function useHotkeys(bindings: Record<string, (event: KeyboardEvent) => void>, enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing =
        target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable);
      if (typing || event.metaKey || event.ctrlKey || event.altKey) return;
      const action = bindings[event.key];
      if (action) {
        event.preventDefault();
        action(event);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [bindings, enabled]);
}

const ORDER_KEY = "case-desk:inbox-order";

export function saveInboxOrder(jobIds: string[], search: string) {
  try {
    sessionStorage.setItem(ORDER_KEY, JSON.stringify({ jobIds, search }));
  } catch {
    /* storage unavailable: [ and ] navigation just stays off */
  }
}

export function readInboxOrder(): { jobIds: string[]; search: string } {
  try {
    const raw = sessionStorage.getItem(ORDER_KEY);
    return raw ? JSON.parse(raw) : { jobIds: [], search: "" };
  } catch {
    return { jobIds: [], search: "" };
  }
}
