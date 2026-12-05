/** Consent guard for a live demo take: a Compose target spends real API credit. */
export function refuseUnlessConfirmed(compose: boolean, confirm: string | undefined): void {
  if (compose && confirm !== "1") {
    throw new Error("refusing a live take without DEMO_CONFIRM=1");
  }
}
