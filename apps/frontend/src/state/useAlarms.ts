import { useQuery } from "@tanstack/react-query";
import { getAlarms } from "../api/client";

/** The one alarm query; the list and the "Alarms (n)" count share its cache entry. */
export function useAlarms() {
  return useQuery({ queryKey: ["alarms"], queryFn: getAlarms, refetchInterval: 30_000 });
}
